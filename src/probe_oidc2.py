"""主攻 web：用新账号 + 精确取码（只认发码后新增的邮件）登录，然后探测 OIDC/checkpoint 端点。"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for, BASE

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
EMAIL = sys.argv[1] if len(sys.argv) > 1 else 'user@example.com'
CC = (sys.argv[2] if len(sys.argv) > 2 else 'au').lower()
HERE = os.path.dirname(os.path.abspath(__file__))


def msgs(mail, addr, limit=10):
    st, txt = mail.messages(addr, limit=limit)
    try:
        return (json.loads(txt).get('data') or {}).get('messages') or []
    except Exception:
        return []


def newest_ts(ms):
    if not ms:
        return ''
    return max((m.get('createdAt') or '') for m in ms)


def code_after(mail, addr, after, tries=12):
    """只认 createdAt > after 的邮件（避免旧码）。"""
    for _ in range(tries):
        for m in sorted(msgs(mail, addr), key=lambda x: x.get('createdAt') or '', reverse=True):
            ts = m.get('createdAt') or ''
            if after and ts <= after:
                break
            subj = (m.get('subject') or '')
            mm = re.search(r'(\d{6})', subj)
            if mm:
                return mm.group(1), subj, ts
        time.sleep(6)
    return None, None, None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    f = HarFlow(ctx, CC.upper())

    before = newest_ts(msgs(mail, EMAIL))
    print(f'账号 {EMAIL}  发码前最新邮件时间: {before}', flush=True)

    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, txt = f._do('POST', '/api/auth/native/send-otp',
                    {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('send-otp:', st, txt[:120], flush=True)

    time.sleep(12)
    code, subj, ts = code_after(mail, EMAIL, before)
    print(f'新邮件码: {code}  ({subj})  @{ts}', flush=True)
    if not code:
        print('没取到新码，退出'); ctx.close(); sys.exit(1)

    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, txt[:220], flush=True)
    if st not in (200, 201):
        print('确认失败，退出'); ctx.close(); sys.exit(1)

    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('select-account:', st, txt[:220], flush=True)

    sess = {}
    try:
        sess = json.loads(txt).get('auth_meta_session') or {}
    except Exception:
        pass
    ck = {c['name']: c['value'] for c in ctx.cookies()}
    print('cookies:', sorted(ck.keys()), flush=True)

    print('\n=== /api/auth/check ===')
    st, txt = f._do('POST', '/api/auth/check', {})
    print('  ->', st, txt[:260], flush=True)

    print('\n=== /api/hatch/access ===')
    st, txt = f._do('GET', '/api/hatch/access')
    print('  ->', st, txt[:280], flush=True)

    ck_url = None
    try:
        ck_url = json.loads(txt).get('checkpoint_url')
    except Exception:
        pass
    print('  checkpoint_url:', ck_url, flush=True)

    print('\n=== OIDC / checkpoint 端点 ===')
    for path, method, body in (
        ('/api/auth/checkpoint/terminate?destination=oidc&return_to=%2Faccess%2Finvite',
         'POST', {}),
        ('/api/oidc/start?return_to=%2Faccess%2Finvite', 'GET', None),
        ('/api/oidc/mma/start', 'POST', {}),
        ('/api/auth/native/bootstrap?resume_provider_completion=1', 'POST', {}),
    ):
        try:
            st, txt = f._do(method, path, body)
            print(f'  {method} {path[:60]} -> {st}  {str(txt)[:280]}', flush=True)
        except Exception as e:
            print(f'  {method} {path[:60]} -> ERR {type(e).__name__}', flush=True)

    json.dump({'email': EMAIL, 'cc': CC, 'cookies': ck, 'session': sess,
               'checkpoint_url': ck_url},
              open(os.path.join(HERE, 'last_login.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('\n已保存 last_login.json')
    ctx.close()
