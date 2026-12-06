"""测 web 端 onboarding：/api/auth/native/aymh-cards 及相关 auth/native 子路径。"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
EMAIL = sys.argv[1] if len(sys.argv) > 1 else 'user@example.com'   # 半成品号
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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900},
                                   ignore_https_errors=True)
    f = HarFlow(ctx, CC.upper())
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, txt = f._do('POST', '/api/auth/native/send-otp',
                    {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print(f'send-otp: {st}', flush=True)
    time.sleep(12)
    c = code_after(mail, EMAIL, before)
    print('码:', c, flush=True)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': c, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print(f'confirm-otp: {st}', flush=True)
    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print(f'select-account: {st}', flush=True)
    print('cookies:', [x['name'] for x in ctx.cookies()], flush=True)

    # 半成品号的关键 onboarding 探测
    probes = [
        ('GET', '/api/auth/native/aymh-cards', None),
        ('POST', '/api/auth/native/aymh-cards', {}),
        ('POST', '/api/auth/native/aymh-cards', {'cards': []}),
        ('GET', '/api/auth/native/state', None),
        ('GET', '/api/auth/native/bootstrap', None),
        ('POST', '/api/auth/native/bootstrap', {}),
        ('GET', '/api/auth/native/onboarding', None),
        ('POST', '/api/auth/native/completion', {}),
    ]
    for m, p, b in probes:
        try:
            st, t = f._do(m, p, b)
            print(f'  {m:<5} {p:<40} -> {st}  {str(t)[:260]}', flush=True)
        except Exception as e:
            print(f'  {m} {p} -> ERR {type(e).__name__}', flush=True)
        time.sleep(1)

    print('\n=== /api/auth/check ===', flush=True)
    st, t = f._do('POST', '/api/auth/check', {})
    print(f'  -> {st}  {str(t)[:400]}', flush=True)

    ctx.close()
