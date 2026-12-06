"""实时抓 muse.ai 当前加载的 JS（最新版），全量提取路径，重点找 native/* 子路径与激活相关。"""
import json, os, re, sys, time
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'js_live')
os.makedirs(OUT, exist_ok=True)

PATHS = defaultdict(set)
NATIVE = set()


def harvest(txt, tag):
    for m in re.finditer(r'["\'`](/api/[A-Za-z0-9_\-./${}%:~*]{1,140})["\'`]', txt):
        PATHS[m.group(1)].add(tag)
    for m in re.finditer(r'/api/auth/native/([A-Za-z0-9_\-.${}]{1,60})', txt):
        NATIVE.add(m.group(1))
    for m in re.finditer(r'"/api/auth/native"\+([A-Za-z0-9_"\'./]{1,80})', txt):
        NATIVE.add('CONCAT:' + m.group(1)[:60])


with BrowserMail215(envload.get('MAIL215_API_KEY'), envload.get('MAIL215_BASE'),
                    proxy=proxy_for('jp')) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()
    scripts = set()

    def on_res(r):
        if '.js' in r.url and r.status == 200:
            scripts.add(r.url)

    page.on('response', on_res)

    # 1) 首页（未登录）
    print('=== 抓首页 JS ===', flush=True)
    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=60000)
    time.sleep(3)

    # 2) 登录一个已开户号，再抓（主界面 JS 才是关键）
    EMAIL = 'user@example.com'
    try:
        f = HarFlow(ctx, 'JP')
        f._do('GET', '/api/consent/status')
        f._do('POST', '/api/auth/native/restart')
        st, _ = f._do('POST', '/api/auth/native/send-otp',
                      {'contact_point': EMAIL, 'region': 'JP'}, 'login_home')
        print('send-otp:', st, flush=True)
        time.sleep(10)
        # 用 215 取码
        import json as _j
        for _ in range(12):
            t = mail.messages(EMAIL, limit=8)[1]
            ms = (_j.loads(t).get('data') or {}).get('messages') or []
            code = None
            for m in sorted(ms, key=lambda x: x.get('createdAt') or '', reverse=True):
                mm = re.search(r'(\d{6})', m.get('subject') or '')
                if mm:
                    code = mm.group(1); break
            if code:
                break
            time.sleep(6)
        print('码:', code, flush=True)
        f._do('POST', '/api/auth/native/confirm-otp',
              {'otp_code': code, 'remember_device': True,
               'supports_muse_link_transparency': True,
               'security_key_related_origins': True}, 'login_home')
        print('已登录', flush=True)
        # 不清空：JS 是静态资源，首次加载即可
        print('\n=== 抓登录后主界面 JS ===', flush=True)
        page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=60000)
        time.sleep(8)
    except Exception as e:
        print('登录/抓取异常:', type(e).__name__, flush=True)

    print(f'捕获 JS: {len(scripts)}', flush=True)

    # 3) 下载并解析
    for i, u in enumerate(sorted(scripts)):
        try:
            r = ctx.request.get(u, headers={'Accept': '*/*'})
            if r.status != 200:
                continue
            name = f'{i:03d}_' + u.split('/')[-1].split('?')[0]
            open(os.path.join(OUT, name), 'w', encoding='utf-8', errors='ignore').write(r.text())
            harvest(r.text(), name)
        except Exception:
            pass

    print(f'\n=== 全部 /api 路径: {len(PATHS)} ===')
    for p in sorted(PATHS):
        print(f'  {p}')

    print(f'\n=== native/* 子路径: {len(NATIVE)} ===')
    for n in sorted(NATIVE):
        print(f'  native/{n}')

    # 4) 关键词筛
    print('\n=== 激活/邀请/开通 相关 ===')
    for k in ('activate', 'activation', 'provision', 'onboard', 'welcome', 'access',
              'invite', 'redeem', 'waitlist', 'tos', 'vm', 'setup', 'eligib',
              'entitle', 'claim', 'grant'):
        hits = [p for p in PATHS if k in p.lower()]
        hits += [f'native/{n}' for n in NATIVE if k in n.lower()]
        if hits:
            print(f'  [{k}] {hits}')

    page.screenshot(path=os.path.join(HERE, 'live_js_page.png'), full_page=True)
    ctx.close()
