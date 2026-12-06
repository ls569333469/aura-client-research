"""按字段字典的正确路径：/api/auth/check 的 entitlement 分支 -> /blocked 页面（资格=邀请码入口）。
登录后访问 /blocked，抓页面与接口。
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'au').lower()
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


def code_after(mail, addr, after):
    for _ in range(12):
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
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()

    def on_req(r):
        if '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:250]})

    def on_res(r):
        try:
            txt = r.text()[:300] if '/api/' in r.url else ''
        except Exception:
            txt = ''
        for x in NET:
            if x['url'] == r.url.split('?')[0] and 'status' not in x:
                x['status'] = r.status
                x['res'] = txt

    page.on('request', on_req)
    page.on('response', on_res)

    f = HarFlow(ctx, CC.upper())
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, _ = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('send-otp:', st, flush=True)
    time.sleep(12)
    code = code_after(mail, EMAIL, before)
    print('码:', code, flush=True)
    st, _ = f._do('POST', '/api/auth/native/confirm-otp',
                  {'otp_code': code, 'remember_device': True,
                   'supports_muse_link_transparency': True,
                   'security_key_related_origins': True}, 'login_home')
    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('login ok:', st, flush=True)

    # 关键：先看 /api/auth/check 落哪个分支
    st, txt = f._do('POST', '/api/auth/check', {})
    print('\n/api/auth/check:', st, txt[:300], flush=True)

    # 访问 /blocked 与 /access（两条落地页）
    for path in ('/blocked', '/blocked?checkpoint_return=1', '/access'):
        print(f'\n=== 打开 {path} ===', flush=True)
        try:
            page.goto('https://muse.ai' + path, wait_until='domcontentloaded', timeout=45000)
            time.sleep(12)
            print('  URL:', page.url)
            body = page.inner_text('body')
            print('  文本:', body[:600].replace('\n', ' | '), flush=True)
            # 找输入框（邀请码）
            for el in page.query_selector_all('input'):
                try:
                    print('  input:', el.evaluate('e=>({ph:e.placeholder,type:e.type})'))
                except Exception:
                    pass
        except Exception as e:
            print('  err', e)

    page.screenshot(path=os.path.join(HERE, 'blocked_page.png'), full_page=True)

    print('\n=== 本阶段 API ===')
    for x in NET[-20:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:180]}")
    ctx.close()
