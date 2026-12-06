"""验证：号登录后能否进入"给 agent 起名字"的 onboarding 页面。

候选页面路径逐个试，抓渲染文本 + 该页发出的 API 请求。
"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
EMAIL = sys.argv[1] if len(sys.argv) > 1 else 'user@example.com'
CC = (sys.argv[2] if len(sys.argv) > 2 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))

CANDIDATES = ['/welcome', '/setup', '/onboarding', '/name', '/assistant',
              '/api/auth/native/viewer/name', '/access', '/', '/chat']


def msgs(mail, addr, retries=4):
    for i in range(retries):
        try:
            st, txt = mail.messages(addr, limit=10)
            return (json.loads(txt).get('data') or {}).get('messages') or []
        except Exception:
            if i == 0:
                try:
                    mail._warmup()
                except Exception:
                    pass
            time.sleep(4)
    return []


def newest(ms):
    return max(((m.get('createdAt') or '') for m in ms), default='')


def code_after(mail, addr, after, tries=14):
    for _ in range(tries):
        for m in sorted(msgs(mail, addr), key=lambda x: x.get('createdAt') or '', reverse=True):
            ts = m.get('createdAt') or ''
            if after and ts <= after:
                break
            mm = re.search(r'(\d{6})', m.get('subject') or '')
            if mm:
                return mm.group(1)
        time.sleep(6)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()
    NET = []

    def on_req(r):
        if '/api/' in r.url:
            NET.append((r.method, r.url.split('?')[0], r.status if hasattr(r, 'status') else ''))

    page.on('request', lambda r: NET.append((r.method, r.url.split('?')[0])))

    f = HarFlow(ctx, CC.upper())
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    time.sleep(12)
    c = code_after(mail, EMAIL, before)
    print('码:', c, flush=True)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': c, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    st, t = f._do('POST', '/api/auth/native/select-account',
                  {'account_id': '0', 'remember_device': True,
                   'security_key_related_origins': True}, 'login_home')
    print('select-account:', st, flush=True)
    print('cookies:', [x['name'] for x in ctx.cookies()], flush=True)

    for path in CANDIDATES:
        print(f'\n=== 打开 {path} ===', flush=True)
        NET.clear()
        try:
            page.goto('https://muse.ai' + path, wait_until='domcontentloaded', timeout=45000)
            time.sleep(10)
            print('  final URL:', page.url, flush=True)
            body = page.inner_text('body')
            print('  文本:', (body[:400] or '(空白)').replace('\n', ' | '), flush=True)
            # 是否出现"起名字"特征
            kws = ['你想叫我什么', 'name', '名前', '起名', 'What should I call',
                   'assistant', 'エージェント', 'call you']
            hit = [k for k in kws if k in body]
            if hit:
                print(f'  ★★ 起名特征命中: {hit}', flush=True)
            inputs = page.query_selector_all('input, textarea')
            for el in inputs[:5]:
                try:
                    ph = (el.evaluate('e=>e.placeholder') or '')
                    print(f'  输入框 ph={ph[:40]!r}')
                except Exception:
                    pass
            print('  本页 API:', [f'{m} {u.replace("https://muse.ai","")}' for m, u in NET[:8]], flush=True)
            page.screenshot(path=os.path.join(HERE, f'namepg_{path.strip("/").replace("/","_") or "root"}.png'),
                            full_page=True)
        except Exception as e:
            print('  err', type(e).__name__, flush=True)
    ctx.close()
