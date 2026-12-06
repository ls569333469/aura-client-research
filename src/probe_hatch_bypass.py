"""深度探测 /api/hatch/* 的 403 到底缺什么：系统测试各种 header / token 组合。

思路：注册接口（/api/auth/native/*）同 session 能过，只有 /api/hatch/* 被 checkpointRequired 拦，
      说明差异在 header/token 组合，而不是账号被封。
"""
import json, os, re, sys, time, uuid

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for, HDRS, BASE

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
EMAILDEF = 'user@example.com'
EMAIL = sys.argv[1] if len(sys.argv) > 1 else EMAILDEF
CC = (sys.argv[2] if len(sys.argv) > 2 else 'de').lower()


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
        time.sleep(5)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    f = HarFlow(ctx, CC.upper())

    # 登录（注册通道，不触发 checkpoint）
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    time.sleep(6)
    code = latest_code(mail, EMAIL)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('select-account:', st, flush=True)
    sess = {}
    try:
        sess = json.loads(txt).get('auth_meta_session') or {}
    except Exception:
        pass
    frl = sess.get('frl_access_token') or ''
    print('frl_token:', (frl[:24] + '...') if frl else '无', flush=True)

    ck = {}
    for c in ctx.cookies():
        ck[c['name']] = c['value']
    print('cookies:', sorted(ck.keys()), flush=True)
    cookie_hdr = '; '.join(f'{k}={v}' for k, v in ck.items())
    csrf = next((v for k, v in ck.items() if 'csrf' in k), '')
    csrf_tok = csrf.split('.')[0] if '.' in csrf else csrf

    dev = uuid.uuid4()
    wf = str(uuid.uuid4())

    # 组合矩阵
    combos = []
    combos.append(('仅 cookie', {'Cookie': cookie_hdr}))
    combos.append(('cookie+csrf', {'Cookie': cookie_hdr, 'X-Hatch-CSRF-Token': csrf_tok}))
    combos.append(('cookie+csrf+wf', {'Cookie': cookie_hdr, 'X-Hatch-CSRF-Token': csrf_tok,
                                    'X-Hatch-Waterfall-Id': wf}))
    combos.append(('cookie+csrf+wf+entry', {'Cookie': cookie_hdr, 'X-Hatch-CSRF-Token': csrf_tok,
                                          'X-Hatch-Waterfall-Id': wf,
                                          'X-Hatch-Caa-Reg-Entry-Point': 'login_home'}))
    if frl:
        combos.append(('cookie+Bearer', {'Cookie': cookie_hdr, 'Authorization': f'Bearer {frl}'}))
        combos.append(('仅 Bearer', {'Authorization': f'Bearer {frl}'}))
    combos.append(('cookie+全套hatch头+device', {
        'Cookie': cookie_hdr, 'X-Hatch-CSRF-Token': csrf_tok,
        'X-Hatch-Waterfall-Id': wf, 'X-Hatch-Caa-Reg-Entry-Point': 'login_home',
        'X-FB-Device-ID': str(dev), 'X-Meta-USDID-Missing': '1',
        'X-ANDROID-ID': str(dev).replace('-', '')[:16],
        'X-FB-Integrity-Machine-Id': str(dev)}))
    combos.append(('cookie+App UA', {
        'Cookie': cookie_hdr,
        'User-Agent': 'Muse/18.0.0.8.161 (Android 12; NTH-AN00)'}))

    targets = ['/api/hatch/access', '/api/hatch/activation_statuses', '/api/hatch/invite']

    print('\n=== 组合矩阵（GET）===')
    for label, extra in combos:
        for t in targets:
            h = dict(HDRS)
            h.update(extra)
            try:
                r = ctx.request.get(BASE + t, headers=h)
                body = r.text()[:150].replace('\n', ' ')
                flag = 'OK' if r.status < 400 else ''
                print(f'  {label:<28} {t.split("/")[-1]:<20} -> {r.status} {flag}  {body}', flush=True)
            except Exception as e:
                print(f'  {label:<28} {t.split("/")[-1]:<20} -> ERR {type(e).__name__}', flush=True)
        print()

    # 再试 POST redeem
    print('=== POST /api/hatch/invite_code/redeem（各种组合）===')
    for label, extra in combos:
        h = dict(HDRS)
        h.update(extra)
        try:
            r = ctx.request.post(BASE + '/api/hatch/invite_code/redeem',
                                 headers=h, data=json.dumps({'code': 'TESTCODE'}))
            print(f'  {label:<28} -> {r.status}  {r.text()[:200]}', flush=True)
        except Exception as e:
            print(f'  {label:<28} -> ERR {type(e).__name__}', flush=True)

    json.dump({'email': EMAIL, 'cookies': ck, 'session': sess},
              open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'last_login.json'),
                   'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    ctx.close()
