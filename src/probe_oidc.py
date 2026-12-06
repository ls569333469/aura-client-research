"""主攻 web：用纯协议登录（带重试）后，探测 OIDC / checkpoint 相关端点，
寻找"用 API 完成身份授权、绕过人工 checkpoint"的路径。
"""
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'de').lower()


def latest_code(mail, addr, after_id=None):
    """取最新邮件里的码（发码后等新邮件）。"""
    for _ in range(12):
        st, txt = mail.messages(addr, limit=8)
        try:
            msgs = (json.loads(txt).get('data') or {}).get('messages') or []
        except Exception:
            msgs = []
        if msgs:
            newest = sorted(msgs, key=lambda x: x.get('createdAt') or '', reverse=True)[0]
            m = re.search(r'(\d{6})', newest.get('subject') or '')
            if m:
                return m.group(1)
        time.sleep(6)
    return None


def login(ctx, mail, email, cc):
    f = HarFlow(ctx, cc.upper())
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, _ = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': email, 'region': cc.upper()}, 'login_home')
    print('send-otp:', st, flush=True)
    if st not in (200, 201):
        return None, None
    time.sleep(10)
    code = latest_code(mail, email)
    print('码:', code, flush=True)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, txt[:200], flush=True)
    if st not in (200, 201):
        return None, None
    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('select-account:', st, txt[:220], flush=True)
    if st not in (200, 201):
        return None, None
    sess = {}
    try:
        sess = json.loads(txt).get('auth_meta_session') or {}
    except Exception:
        pass
    return f, sess


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    f, sess = login(ctx, mail, EMAIL, CC)
    if not f:
        print('登录失败，退出'); ctx.close(); sys.exit(1)

    ck = {c['name']: c['value'] for c in ctx.cookies()}
    print('cookies:', sorted(ck.keys()), ' hatch_sess:', 'hatch_sess' in ck, flush=True)
    frl = (sess or {}).get('frl_access_token', '')

    print('\n=== 1) /api/auth/check ===')
    st, txt = f._do('POST', '/api/auth/check', {})
    print('  ->', st, txt[:250], flush=True)

    print('\n=== 2) /api/hatch/access（有 session 时才看 403/200）===')
    st, txt = f._do('GET', '/api/hatch/access')
    print('  ->', st, txt[:300], flush=True)

    print('\n=== 3) OIDC 入口探测 ===')
    for path, method, body in (
        ('/api/oidc/start', 'GET', None),
        ('/api/oidc/start?return_to=%2Faccess%2Finvite', 'GET', None),
        ('/api/oidc/mma/start', 'POST', {}),
        ('/api/auth/checkpoint/terminate', 'POST', {}),
    ):
        try:
            st, txt = f._do(method, path, body)
            print(f'  {method} {path} -> {st}  {str(txt)[:300]}', flush=True)
        except Exception as e:
            print(f'  {method} {path} -> ERR {type(e).__name__}', flush=True)

    print('\n=== 4) 带 Bearer frl 调 hatch ===')
    for path in ('/api/hatch/access', '/api/hatch/activation_statuses'):
        r = ctx.request.get(BASE + path, headers={
            'Accept': 'application/json', 'Authorization': f'Bearer {frl}'})
        print(f'  {path} -> {r.status}  {r.text()[:200]}', flush=True)

    json.dump({'email': EMAIL, 'cookies': ck, 'session': sess},
              open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'last_login.json'),
                   'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('\n已保存 last_login.json')
    ctx.close()
