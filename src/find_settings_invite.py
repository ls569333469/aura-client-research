"""用已激活的买来号进入主界面，找「设置 -> 邀请码」入口（这才是兑现的地方）。"""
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
CC = (sys.argv[3] if len(sys.argv) > 3 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []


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

    def on_req(r):
        if '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:300]})

    def on_res(r):
        try:
            t = r.text()[:400] if '/api/' in r.url else ''
        except Exception:
            t = ''
        for x in NET:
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
    print('登录码:', code, flush=True)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': code, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    print('已登录', flush=True)

    for path in ('/chat', '/', '/library'):
        print(f'\n=== 打开 {path} ===', flush=True)
        try:
            page.goto('https://muse.ai' + path, wait_until='domcontentloaded', timeout=60000)
            time.sleep(14)
            print('  URL:', page.url)
            body = page.inner_text('body')
            print('  文本:', body[:400].replace('\n', ' | '), flush=True)
            btns = []
            for b in page.query_selector_all('button, a'):
                t = (b.inner_text() or '').strip()
                if t and len(t) < 40:
                    btns.append(t)
            print('  可点元素:', btns[:14], flush=True)
            if path == '/chat':
                page.screenshot(path=os.path.join(HERE, 'chat_main.png'), full_page=True)
                break
        except Exception as e:
            print('  err', e)

    print('\n=== API 清单 ===')
    for x in NET[-16:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:200]}")
    ctx.close()
