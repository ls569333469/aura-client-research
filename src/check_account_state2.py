"""完整登录链路：login -> 选账号(/bootstrap) -> 拿 abra token -> 查 activation_statuses。

目标：回答"我们的号是候补、已激活、还是能填邀请码"。
"""
import json, os, sys, time, re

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


def latest_code(mail, addr, retries=6, gap=8):
    for _ in range(retries):
        st, txt = mail.messages(addr, limit=5)
        try:
            msgs = (json.loads(txt).get('data') or {}).get('messages') or []
        except Exception:
            msgs = []
        if msgs:
            newest = sorted(msgs, key=lambda x: x.get('createdAt') or '', reverse=True)[0]
            m = re.search(r'(\d{6})', newest.get('subject') or '')
            if m:
                return m.group(1), newest.get('subject')
        time.sleep(gap)
    return None, None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
    f = HarFlow(ctx, CC.upper())
    print(f'=== {EMAIL} via {CC.upper()} ===', flush=True)

    f.bootstrap()
    st, txt = f._do('POST', '/api/auth/native/send-otp',
                    {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('send-otp:', st, txt[:160], flush=True)
    time.sleep(5)
    code, subj = latest_code(mail, EMAIL)
    print('最新码:', code, '|', subj, flush=True)
    if not code:
        print('取码失败'); ctx.close(); sys.exit(1)

    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, txt[:500], flush=True)
    try:
        j = json.loads(txt)
        print('  registration_state:', j.get('registration_state'), flush=True)
        print('  accounts:', json.dumps(j.get('accounts'), ensure_ascii=False)[:300], flush=True)
        if j.get('auth_meta_session'):
            print('  auth_meta_session:', json.dumps(j['auth_meta_session'], ensure_ascii=False)[:200])
    except Exception:
        pass

    # 选账号继续
    for path in ('/api/auth/native/bootstrap?resume_provider_completion=1',
                 '/api/auth/native/saved-accounts',
                 '/api/auth/native/start'):
        try:
            st, txt = f._do('POST', path, {})
            print(f'POST {path}: {st}  {str(txt)[:500]}', flush=True)
        except Exception as e:
            print(f'POST {path}: ERR {type(e).__name__}', flush=True)
        time.sleep(1)

    # 再查 check
    try:
        st, txt = f._do('POST', '/api/auth/check', {})
        print(f'check: {st} {str(txt)[:400]}', flush=True)
    except Exception as e:
        print('check err', e)

    print('cookies:', [(c['name'], c['value'][:12]) for c in ctx.cookies()], flush=True)

    # 用拿到的任何 token 调 hatch-api
    tok = None
    for c in ctx.cookies():
        if c['name'] in ('hatch_sess', 'abra_access_token'):
            tok = c['value']
            break
    if tok:
        import urllib.request
        for u in ('https://hatch-api.meta.ai/hatch/activation_statuses',
                  'https://hatch-api.meta.ai/hatch/viewer/profile'):
            try:
                req = urllib.request.Request(u, headers={
                    'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json',
                    'Authorization': f'Bearer {tok}',
                    'Cookie': f'hatch_sess={tok}'})
                with urllib.request.urlopen(req, timeout=20) as r:
                    print(f'{u.rsplit("/",1)[-1]}: {r.status} {r.read()[:600]}', flush=True)
            except Exception as e:
                print(f'{u.rsplit("/",1)[-1]}: {type(e).__name__} {str(e)[:100]}', flush=True)

    ctx.close()
