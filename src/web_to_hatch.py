"""纯协议登录（含 select-account）→ 拿全部 cookie/token → 试调 hatch 状态接口。

目标：确认 web 登录态能否直接读 activation_statuses / 邀请码（省掉 MuMu 环节）。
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'de').lower()
HERE = os.path.dirname(os.path.abspath(__file__))


def latest_code(mail, addr):
    for _ in range(10):
        st, txt = mail.messages(addr, limit=5)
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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
    f = HarFlow(ctx, CC.upper())
    print(f'=== 登录 {EMAIL} ===', flush=True)
    f.bootstrap()

    st, txt = f._do('POST', '/api/auth/native/send-otp',
                    {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('send-otp:', st, txt[:140], flush=True)
    time.sleep(5)
    code = latest_code(mail, EMAIL)
    print('码:', code, flush=True)

    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, txt[:260], flush=True)
    sess = {}
    try:
        j = json.loads(txt)
        sess = j.get('auth_meta_session') or {}
        print('  state:', j.get('registration_state'), ' accounts:', len(j.get('accounts') or []))
    except Exception:
        pass

    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('select-account:', st, txt[:400], flush=True)
    try:
        j = json.loads(txt)
        sess = j.get('auth_meta_session') or sess
    except Exception:
        pass

    print('\n=== 全部 cookie ===')
    ck = {}
    for c in ctx.cookies():
        print(f'  {c["name"]} = {c["value"][:40]}  (len={len(c["value"])}, {c["domain"]})')
        ck[c['name']] = c['value']

    tok = (sess.get('frl_access_token') or ck.get('hatch_sess') or ck.get('abra_access_token') or '')
    print('\n可用 token:', (tok[:40] + '...') if tok else '无')

    import urllib.request

    def call(url, auth_mode):
        h = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
        if auth_mode == 'bearer' and tok:
            h['Authorization'] = f'Bearer {tok}'
        elif auth_mode == 'cookie':
            h['Cookie'] = '; '.join(f'{k}={v}' for k, v in ck.items())
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=20) as r:
                return r.status, r.read()[:500]
        except Exception as e:
            return type(e).__name__, str(e)[:120]

    print('\n=== 试 hatch-api（cookie / bearer 两种）===')
    for u in ('https://hatch-api.meta.ai/hatch/activation_statuses',
              'https://hatch-api.meta.ai/hatch/invite',
              'https://muse.ai/api/hatch/oauth/callback'):
        for mode in ('cookie', 'bearer'):
            st, body = call(u, mode)
            print(f'  [{mode}] {u.rsplit("/",1)[-1]:<22} -> {st}  {str(body)[:200]}', flush=True)

    # 保存 session 供复用
    json.dump({'email': EMAIL, 'cc': CC, 'cookies': ck, 'session': sess},
              open(os.path.join(HERE, 'last_login.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('\n已保存 last_login.json（含 cookie 与 token，勿外传）')
    ctx.close()
