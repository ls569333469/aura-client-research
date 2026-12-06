"""用 web 会话补齐 App 的激活六步，看能否把 has_muse_account 变 true。

依据 docs/21、docs/26 与 app_registration_engine._activate：
  accept_tos(disclosure_version/disclosure_text) -> waitlist/join
  -> save_account(frl_access_token + aymh_device_id) -> dbl_provision
  -> viewer/name(first_name,last_name)
"""
import json, os, re, sys, time, uuid

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900},
                                   ignore_https_errors=True)
    f = HarFlow(ctx, CC.upper())
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, txt = f._do('POST', '/api/auth/native/send-otp',
                    {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    hma = None
    try:
        hma = json.loads(str(txt)).get('has_muse_account')
    except Exception:
        pass
    print(f'send-otp: {st}  has_muse_account={hma}', flush=True)

    time.sleep(12)
    c = code_after(mail, EMAIL, before)
    print('码:', c, flush=True)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': c, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print(f'confirm-otp: {st}', flush=True)
    sess = {}
    try:
        sess = json.loads(str(txt)).get('auth_meta_session') or {}
    except Exception:
        pass
    st2, t2 = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print(f'select-account: {st2}', flush=True)
    try:
        s2 = json.loads(str(t2)).get('auth_meta_session') or {}
        sess = s2 or sess
    except Exception:
        pass
    frl = sess.get('frl_access_token') or ''
    print(f'frl_access_token: {(frl[:20]+"...") if frl else "无"}  frl_account_id={sess.get("frl_account_id")}', flush=True)
    print(f'cookies: {[x["name"] for x in ctx.cookies()]}', flush=True)

    machine = uuid.uuid4().hex[:24]      # 模拟 X-FB-Integrity-Machine-Id
    print(f'自造 aymh_device_id(machine) = {machine}', flush=True)

    steps = {}

    # 1) tos_status 取 disclosure_version / text
    st, t = f._do('GET', '/api/hatch/tos_status')
    steps['tos_status'] = (st, str(t)[:200])
    print(f'\n1) GET /api/hatch/tos_status -> {st}  {str(t)[:200]}', flush=True)
    ver, text = '', ''
    try:
        j = json.loads(str(t))
        ver = j.get('disclosure_version') or ''
        text = j.get('disclosure_text') or ''
    except Exception:
        pass

    # 2) accept_tos
    payloads = []
    if ver and text:
        payloads.append({'disclosure_version': ver, 'disclosure_text': text})
    if ver:
        payloads.append({'disclosure_version': ver})
        payloads.append({'disclosure_version': ver, 'disclosure_entity': ''})
    for pl in payloads:
        st, t = f._do('POST', '/api/hatch/accept_tos', pl)
        print(f'2) POST /api/hatch/accept_tos {sorted(pl)} -> {st}  {str(t)[:180]}', flush=True)
        if 200 <= st < 300:
            break

    # 3) waitlist join
    st, t = f._do('POST', '/api/hatch/waitlist/join', {})
    print(f'3) POST /api/hatch/waitlist/join -> {st}  {str(t)[:180]}', flush=True)

    # 4/5) save_account + dbl_provision
    if frl:
        for step in ('save_account', 'dbl_provision'):
            st, t = f._do('POST', '/api/hatch/auth/' + step,
                          {'frl_access_token': frl, 'aymh_device_id': machine})
            print(f'4/5) POST /api/hatch/auth/{step} -> {st}  {str(t)[:220]}', flush=True)
    else:
        print('4/5) 缺 frl_access_token，跳过', flush=True)

    # 6) viewer/name
    st, t = f._do('POST', '/api/hatch/viewer/name', {'first_name': 'Kenji', 'last_name': 'Sato'})
    print(f'6) POST /api/hatch/viewer/name -> {st}  {str(t)[:180]}', flush=True)

    # 回读
    print('\n=== 回读 ===', flush=True)
    for p in ('/api/hatch/tos_status', '/api/hatch/activation_statuses', '/api/hatch/invite',
              '/api/hatch/access', '/api/hatch/checkpoint/status'):
        st, t = f._do('GET', p)
        print(f'  {p} -> {st}  {str(t)[:300]}', flush=True)

    # 二次判 has_muse_account（重新发码看字段）
    st, t = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    hma2 = None
    try:
        hma2 = json.loads(str(t)).get('has_muse_account')
    except Exception:
        pass
    print(f'\n★ 激活后 has_muse_account = {hma2} （之前 {hma}）', flush=True)
    ctx.close()
