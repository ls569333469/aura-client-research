"""对照实验：用同一个买来的号，分别打开 真码 / 假码 的邀请页，看页面状态差异。

- 真码显示 "Show in library"、假码报错 -> 说明真码已被这个号兑现（成功）
- 两者都显示同样内容 -> 说明页面与码无关，无法判断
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
INBOX = sys.argv[2] if len(sys.argv) > 2 else 'https://inbox.example.com/m/<REDACTED>'
REAL = sys.argv[3] if len(sys.argv) > 3 else '0I2IH2'
FAKE = sys.argv[4] if len(sys.argv) > 4 else 'ZZZZZZ'
CC = (sys.argv[5] if len(sys.argv) > 5 else 'us').lower()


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
    print('已登录\n', flush=True)

    for label, code_s in (('真码', REAL), ('假码', FAKE)):
        url = f'https://muse.ai/invite/{code_s}'
        print(f'=== {label} {code_s} ===', flush=True)
        try:
            page.goto(url, wait_until='domcontentloaded', timeout=60000)
            time.sleep(14)
            print('  URL:', page.url)
            body = page.inner_text('body')
            print('  文本:', body[:500].replace('\n', ' | '), flush=True)
            btns = []
            for b in page.query_selector_all('button, a'):
                t = (b.inner_text() or '').strip()
                if t and len(t) < 50:
                    btns.append(t)
            print('  可点元素:', btns[:8], flush=True)
            page.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                              f'cmp_{label}_{code_s}.png'), full_page=True)
        except Exception as e:
            print('  err', e, flush=True)
        print(flush=True)

    ctx.close()
