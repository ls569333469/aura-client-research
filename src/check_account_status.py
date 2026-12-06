"""查已建账号的最终状态：能不能登录、是候补(waitlist)还是已激活、有没有 VM。

流程：
  1) login flow（restart -> send-otp -> 取码 -> confirm-otp）拿登录 session
  2) 查 web /api/auth/check（POST，带 cookie）
  3) 用 cookie 调 hatch-api /hatch/activation_statuses
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')

EMAIL = sys.argv[1] if len(sys.argv) > 1 else 'user@example.com'
CC = (sys.argv[2] if len(sys.argv) > 2 else 'DE').lower()
ENTRY = envload.get('MUSE_ENTRY', 'login_home')


def show(tag, st, txt):
    print(f'  {tag}: {st}  {str(txt)[:600]}', flush=True)


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
    f = HarFlow(ctx, CC.upper())
    print(f'=== 账号 {EMAIL}（地区 {CC.upper()}）===', flush=True)

    if not f.bootstrap():
        print('restart 失败')
        ctx.close()
        sys.exit(1)

    st, txt = f._do('POST', '/api/auth/native/send-otp',
                    {'contact_point': EMAIL, 'region': CC.upper()}, ENTRY)
    show('send-otp', st, txt)
    try:
        j = json.loads(txt)
        print('  has_muse_account:', j.get('has_muse_account'), ' flow:', j.get('flow'),
              ' registration_state:', j.get('registration_state'), flush=True)
    except Exception:
        pass

    code, _ = mail.wait_code(EMAIL, max_wait=200)
    print('  验证码:', code, flush=True)
    if not code:
        print('取码失败')
        ctx.close()
        sys.exit(1)

    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, ENTRY)
    show('confirm-otp', st, txt)
    try:
        j = json.loads(txt)
        print('  registration_state:', j.get('registration_state'))
        print('  auth_meta_session:', bool(j.get('auth_meta_session')),
              (j.get('auth_meta_session') or {}).get('frl_account_id'))
        print('  tos:', (j.get('tos') or {}).get('content_version'))
        print('  requires_name:', j.get('requires_name'))
    except Exception:
        pass

    for path, method in (('/api/auth/check', 'POST'), ('/api/consent/status', 'GET')):
        try:
            st, txt = f._do(method, path, {} if method == 'POST' else None)
            show(f'web {method} {path}', st, txt)
        except Exception as e:
            print(f'  {path} err {e}')

    for path in ('/api/auth/session', '/api/muse/status', '/api/account/status'):
        try:
            st, txt = f._do('GET', path)
            show(f'web GET {path}', st, txt)
        except Exception as e:
            print(f'  {path} err {e}')

    try:
        cookies = ctx.cookies()
        print('\n  cookies:', [(c['name'], c['value'][:14]) for c in cookies], flush=True)
    except Exception:
        pass

    try:
        tok = None
        for c in ctx.cookies():
            if c['name'] in ('hatch_sess', 'hatch_gw'):
                tok = c['value']
                break
        import urllib.request
        for u in ('https://hatch-api.meta.ai/hatch/activation_statuses',
                  'https://hatch-api.meta.ai/hatch/viewer/profile',
                  'https://hatch-api.meta.ai/hatch/tos_status'):
            req = urllib.request.Request(u, headers={
                'User-Agent': 'muse-app/18.0.0.8.161',
                'Accept': 'application/json',
                **({'Cookie': f'hatch_sess={tok}'} if tok else {})})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    print(f'  hatch-api {u.rsplit("/", 1)[-1]}: {r.status} {r.read()[:400]}', flush=True)
            except Exception as e:
                print(f'  hatch-api {u.rsplit("/", 1)[-1]}: {type(e).__name__} {str(e)[:120]}', flush=True)
    except Exception as e:
        print('  hatch-api 探测失败:', e)

    ctx.close()
