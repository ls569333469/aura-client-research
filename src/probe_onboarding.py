"""用 bootstrap 下发的新 CSRF，正确 POST aymh-cards / onboarding / state，看是否返回 onboarding 卡片。"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for, HDRS, BASE

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
EMAIL = sys.argv[1] if len(sys.argv) > 1 else 'user@example.com'
CC = (sys.argv[2] if len(sys.argv) > 2 else 'us').lower()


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


def post_with_csrf(ctx, path, body, csrf):
    h = dict(HDRS)
    h['X-Hatch-CSRF-Token'] = csrf
    r = ctx.request.post(BASE + path, headers=h, data=json.dumps(body if body is not None else {}))
    return r.status, r.text()


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900},
                                   ignore_https_errors=True)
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

    # 拿 bootstrap 的新 csrf
    st, t = f._do('GET', '/api/auth/native/bootstrap')
    csrf = ''
    try:
        csrf = json.loads(str(t))['csrf_token']
    except Exception:
        pass
    print(f'\nbootstrap: {st}  csrf={csrf[:24]}...', flush=True)
    if not csrf:
        print('没拿到 csrf，退出'); ctx.close(); sys.exit(1)

    probes = [
        ('/api/auth/native/aymh-cards', {}),
        ('/api/auth/native/aymh-cards', {'cards': []}),
        ('/api/auth/native/onboarding', {}),
        ('/api/auth/native/onboarding', {'step': 'name'}),
        ('/api/auth/native/state', {}),
        ('/api/auth/native/name', {'first_name': 'Kenji', 'last_name': 'Sato'}),
        ('/api/auth/native/assistant-name', {'name': 'Muse'}),
        ('/api/auth/native/viewer/name', {'first_name': 'Kenji', 'last_name': 'Sato'}),
    ]
    for p, b in probes:
        try:
            st, t = post_with_csrf(ctx, p, b, csrf)
            print(f'  POST {p:<38} {str(b)[:30]:<32} -> {st}  {str(t)[:300]}', flush=True)
        except Exception as e:
            print(f'  POST {p} -> ERR {type(e).__name__}', flush=True)
        time.sleep(1)

    ctx.close()
