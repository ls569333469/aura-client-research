"""登录后触发 checkpoint，打开 auth.meta.com 的验证页，看它要什么（人机/身份/确认）。

目的：判断 web 端填邀请码是否只差"过一次 checkpoint"。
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

    # 登录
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
    print('select-account:', st, flush=True)

    # 用页面触发 checkpoint（访问 access 页）
    page.goto('https://muse.ai/access/invite', wait_until='domcontentloaded', timeout=45000)
    time.sleep(8)
    print('access/invite URL:', page.url, flush=True)

    # 直接命中 hatch 接口，拿 checkpoint_url
    r = ctx.request.get('https://muse.ai/api/hatch/access',
                        headers={'Accept': 'application/json', 'Referer': 'https://muse.ai/access/invite'})
    print('hatch/access:', r.status, r.text()[:300], flush=True)
    try:
        j = json.loads(r.text())
        ck = j.get('checkpoint_url')
    except Exception:
        ck = None

    if ck:
        print('\n=== 打开 checkpoint 页 ===', ck, flush=True)
        page.goto(ck, wait_until='domcontentloaded', timeout=60000)
        time.sleep(10)
        print('URL:', page.url)
        print('标题:', page.title())
        print('文本:', page.inner_text('body')[:900].replace('\n', ' | '), flush=True)
        page.screenshot(path=os.path.join(HERE, 'checkpoint_page.png'), full_page=True)
        print('\n=== 可交互元素 ===')
        for el in page.query_selector_all('input, button, select'):
            try:
                tag = el.evaluate('e=>e.tagName')
                t = (el.inner_text() or '').strip() if tag != 'INPUT' else el.evaluate('e=>e.placeholder')
                print(f'  <{tag}> {str(t)[:50]}  enabled={el.is_enabled()}')
            except Exception:
                pass
    else:
        print('没有拿到 checkpoint_url')

    ctx.close()
