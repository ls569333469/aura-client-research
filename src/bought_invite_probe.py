"""用买来的号打开邀请页，抓页面渲染时的全部请求/响应 —— 找真正的邀请码兑现接口。"""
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
INBOX = sys.argv[2] if len(sys.argv) > 2 else 'https://inbox.example.com/m/<REDACTED>'
CODE = sys.argv[3] if len(sys.argv) > 3 else '0I2IH2'
CC = (sys.argv[4] if len(sys.argv) > 4 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'bought_invite_requests.jsonl')


def read_code(page, tries=8):
    for _ in range(tries):
        try:
            page.goto(INBOX, wait_until='domcontentloaded', timeout=45000)
            time.sleep(4)
            t = page.inner_text('body')
            m = re.search(r'code\s+(\d{6})', t, re.I) or re.search(r'\b(\d{6})\b', t)
            if m:
                return m.group(1)
        except Exception:
            pass
        time.sleep(4)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    recs = []

    def on_req(r):
        if 'muse.ai' in r.url or 'hatch' in r.url:
            recs.append({'m': r.method, 'url': r.url.split('?')[0],
                         'q': r.url.split('?')[1][:120] if '?' in r.url else '',
                         'hdr': {k: v for k, v in r.headers.items()
                                 if k.lower().startswith(('x-hatch', 'authorization', 'content-type'))},
                         'body': (r.post_data or '')[:400]})

    def on_res(r):
        try:
            t = r.text()[:600]
        except Exception:
            t = ''
        for x in recs:
            if x['url'] == r.url.split('?')[0] and 'status' not in x:
                x['status'] = r.status
                x['res'] = t

    page.on('request', on_req)
    page.on('response', on_res)

    f = HarFlow(ctx, CC.upper())
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    time.sleep(8)
    code = read_code(page)
    print('邮箱码:', code, flush=True)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': code, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    print('已登录', flush=True)

    print(f'\n=== 打开 /invite/{CODE} 并抓全部请求 ===', flush=True)
    recs.clear()
    page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=60000)
    time.sleep(18)

    print('  URL:', page.url)
    print('  文本:', page.inner_text('body')[:600].replace('\n', ' | '), flush=True)

    # 找"接受/兑现"按钮
    for b in page.query_selector_all('button, a'):
        t = (b.inner_text() or '').strip()
        if t and len(t) < 60:
            print('  元素:', t[:50], 'enabled=', b.is_enabled(), flush=True)

    print('\n=== 请求清单（脱敏）===')
    for x in recs:
        if x.get('status') is None:
            continue
        url = x['url'].replace('https://muse.ai', '')
        print(f"  {x['m']} {url:<48} -> {x.get('status')}  body={x['body'][:80]}")
        if x.get('hdr'):
            print(f'      hdr: {x["hdr"]}')
        if x.get('res') and x.get('status', 0) >= 400:
            print(f'      res: {x["res"][:200]}')

    # 找邀请相关请求
    inv = [x for x in recs if 'invite' in x['url'].lower() or 'redeem' in x['url'].lower()]
    print(f'\n=== 邀请相关请求 {len(inv)} 条 ===')
    for x in inv:
        print(json.dumps({k: v for k, v in x.items() if k != 'res'}, ensure_ascii=False)[:400])

    json.dump(recs, open(LOG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('\n已保存', LOG)
    page.screenshot(path=os.path.join(HERE, 'bought_invite_page.png'), full_page=True)
    ctx.close()
