"""测 web 端 /api/auth/save-account（不是 /hatch/auth/save_account），看能否把账号"保存"进 aymh-cards。"""
import json, os, re, sys, time, uuid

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


def call(ctx, method, path, body, csrf):
    h = dict(HDRS)
    if csrf:
        h['X-Hatch-CSRF-Token'] = csrf
    if method == 'POST':
        r = ctx.request.post(BASE + path, headers=h, data=json.dumps(body if body is not None else {}))
    else:
        r = ctx.request.get(BASE + path, headers=h)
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
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': c, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, flush=True)
    st2, t2 = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('select-account:', st2, flush=True)
    frl, acct = '', ''
    try:
        s = json.loads(str(t2)).get('auth_meta_session') or {}
        frl = s.get('frl_access_token') or ''
        acct = s.get('frl_account_id') or ''
    except Exception:
        pass
    print(f'frl={(frl[:18]+"...") if frl else "无"}  account_id={acct}', flush=True)

    machine = uuid.uuid4().hex[:24]
    st, t = f._do('GET', '/api/auth/native/bootstrap')
    csrf = ''
    try:
        csrf = json.loads(str(t))['csrf_token']
    except Exception:
        pass
    print(f'csrf={csrf[:20]}...  machine={machine}', flush=True)

    print('\n=== 各种 save-account payload ===')
    payloads = [
        {'frl_access_token': frl, 'aymh_device_id': machine},
        {'frl_access_token': frl},
        {'aymh_device_id': machine},
        {'account_id': acct, 'frl_access_token': frl, 'aymh_device_id': machine},
        {},
    ]
    for pl in payloads:
        st, t = call(ctx, 'POST', '/api/auth/save-account', pl, csrf)
        print(f'  {sorted(pl)} -> {st}  {str(t)[:260]}', flush=True)
        time.sleep(1)

    print('\n=== 回读 aymh-cards ===')
    st, t = call(ctx, 'POST', '/api/auth/native/aymh-cards', {}, csrf)
    print(f'  -> {st}  {str(t)[:300]}', flush=True)

    print('\n=== 回读 /api/auth/check ===')
    st, t = f._do('POST', '/api/auth/check', {})
    print(f'  -> {st}  {str(t)[:300]}', flush=True)

    print('\n=== 再发码看 has_muse_account ===')
    st, t = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    hma = None
    try:
        hma = json.loads(str(t)).get('has_muse_account')
    except Exception:
        pass
    print(f'  -> {st}  has_muse_account={hma}', flush=True)
    ctx.close()
