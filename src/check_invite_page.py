"""用纯协议登录拿到的 hatch_sess 会话，直接打开 /access/invite，看能否进入并抓到邀请接口。

（之前失败是因为 login 没走完 select-account；现在 select-account 已通。）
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'de').lower()
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []


def latest_code(mail, addr):
    for _ in range(10):
        st, txt = mail.messages(addr, limit=5)
        try:
            msgs = (json.loads(txt).get('data') or {}).get('messages') or []
        except Exception:
            msgs = []
        if msgs:
            newest = sorted(msgs, key=lambda x: x.get('createdAt') or '', reverse=True)[0]
            m = re.search(r'(\d{6})', newest.get('subject') or '')
            if m:
                return m.group(1)
        time.sleep(5)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    page.on('request', lambda r: NET.append({'m': r.method, 'url': r.url.split('?')[0],
                                            'body': (r.post_data or '')[:300]})
            if '/api/' in r.url else None)
    page.on('response', lambda r: [x.update({'status': r.status, 'res': (r.text()[:400] if 'api' in r.url else '')})
                                   for x in NET if x['url'] == r.url.split('?')[0] and 'status' not in x])

    # 1) 纯协议登录（同 context，让 cookie 落在浏览器里）
    f = HarFlow(ctx, CC.upper())
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, _ = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('send-otp:', st, flush=True)
    time.sleep(5)
    code = latest_code(mail, EMAIL)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': code, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('select-account:', st, txt[:150], flush=True)
    print('cookies:', [c['name'] for c in ctx.cookies()], flush=True)

    # 2) 打开邀请页（走页面渲染，带 hatch_sess）
    for path in ('/access/invite', '/access', '/access/waitlist', '/access/disclosure'):
        print(f'\n=== 打开 {path} ===', flush=True)
        try:
            page.goto('https://muse.ai' + path, wait_until='domcontentloaded', timeout=45000)
            time.sleep(6)
            print('  URL:', page.url)
            print('  文本:', page.inner_text('body')[:500].replace('\n', ' | '), flush=True)
        except Exception as e:
            print('  err', e)
    shot = os.path.join(HERE, 'access_invite.png')
    page.screenshot(path=shot, full_page=True)
    print('  截图:', shot)

    # 3) 找输入框（邀请码）
    print('\n=== 页面输入框/按钮 ===')
    for i, el in enumerate(page.query_selector_all('input')):
        try:
            print('  input', i, el.evaluate('e=>({ph:e.placeholder,type:e.type,vis:e.offsetParent!==null})'))
        except Exception:
            pass
    for b in page.query_selector_all('button'):
        t = (b.inner_text() or '').strip()
        if t:
            print('  button:', t[:40], 'enabled=', b.is_enabled())

    print('\n=== 本阶段 API ===')
    for x in NET[-14:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:160]}")
    ctx.close()
