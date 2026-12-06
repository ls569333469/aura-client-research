"""用已开户的日本号登录，进主界面找「设置 > 通用 > 使用量 > 兑换邀请码」入口。"""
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
CODE_REDEEM = sys.argv[2] if len(sys.argv) > 2 else '0I2IH2'
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []


def msgs(mail, addr):
    st, txt = mail.messages(addr, limit=10)
    try:
        return (json.loads(txt).get('data') or {}).get('messages') or []
    except Exception:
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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('jp')) as mail:
    ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1440, 'height': 900}, ignore_https_errors=True)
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

    f = HarFlow(ctx, 'JP')
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': 'JP'}, 'login_home')
    time.sleep(12)
    c = code_after(mail, EMAIL, before)
    print('码:', c, flush=True)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': c, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, str(txt)[:150], flush=True)
    print('已登录，cookies:', [x['name'] for x in ctx.cookies()], flush=True)

    # 进主界面
    print('\n=== 打开 https://muse.ai/ ===', flush=True)
    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=60000)
    time.sleep(16)
    print('  URL:', page.url)
    body = page.inner_text('body')
    print('  文本:', (body[:500] or '(空白)').replace('\n', ' | '), flush=True)

    # 列出可点元素
    print('\n=== 可点元素 ===')
    for el in page.query_selector_all('button, a, [role="button"]'):
        try:
            t = (el.inner_text() or '').strip()
            label = el.evaluate('e=>e.getAttribute("aria-label")') or ''
            if (t or label) and len(t) < 40:
                print(f'  {t[:34]!r} aria={label[:24]!r}')
        except Exception:
            pass

    page.screenshot(path=os.path.join(HERE, 'jp_main_ui.png'), full_page=True)
    print('\n截图: jp_main_ui.png', flush=True)
    print('\n=== API ===')
    for x in NET[-12:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:160]}")
    ctx.close()
