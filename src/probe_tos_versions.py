"""打印 restart / confirm-otp 的完整 tos 结构，并试各种 tos_content_version 直到 register-completion 成功。"""
import json, os, random, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
CC = (sys.argv[1] if len(sys.argv) > 1 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    st, addr, raw = mail.create(None, None, None)
    print(f'新邮箱: {addr}', flush=True)

    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()
    NET = []
    page.on('request', lambda r: NET.append((r.method, r.url.split('?')[0])) if '/api/' in r.url else None)

    f = HarFlow(ctx, CC.upper())
    f._do('GET', '/api/consent/status')
    st, t = f._do('POST', '/api/auth/native/restart')
    print('\n=== restart 响应的 tos ===', flush=True)
    try:
        j = json.loads(str(t))
        print(json.dumps(j.get('tos'), ensure_ascii=False)[:800], flush=True)
        print('keys:', list(j.keys()), flush=True)
    except Exception as e:
        print('parse err', e, flush=True)

    st, t = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': addr, 'region': CC.upper()}, 'signup_home')
    print('\nsend-otp:', st, flush=True)
    code, subj = mail.wait_code(addr, max_wait=240)
    print('注册码:', code, flush=True)

    st, t = f._do('POST', '/api/auth/native/confirm-otp',
                  {'otp_code': code, 'remember_device': True,
                   'supports_muse_link_transparency': True,
                   'security_key_related_origins': True}, 'signup_home')
    print('\n=== confirm-otp 响应（完整）===', flush=True)
    try:
        j = json.loads(str(t))
        print('keys:', list(j.keys()), flush=True)
        print(json.dumps(j.get('tos'), ensure_ascii=False)[:1200], flush=True)
    except Exception:
        print(str(t)[:600], flush=True)

    # 收集候选版本
    cands = set()
    try:
        j = json.loads(str(t))
        tv = (j.get('tos') or {})
        for k in ('content_version', 'version', 'disclosure_version', 'tos_version'):
            if tv.get(k):
                cands.add(str(tv[k]))
        # clause 数组里可能的 token
        for c in (tv.get('clause') or []):
            if isinstance(c, dict) and c.get('token'):
                cands.add('token:' + str(c['token']))
    except Exception:
        pass
    # 常见版本串
    for v in ('ntm_create_account:default_v1_meta_account_v3+docs_v2',
              'ntm_create_account:default_v1',
              'default_v1',
              'HATCH_ROW_v0',
              'ntm_create_account:default_v1_meta_account_v3'):
        cands.add(v)
    print('\n候选版本:', flush=True)
    for c in sorted(cands):
        print('  ', c, flush=True)

    dob = f'1995-{random.randint(1,12):02d}-{random.randint(1,28):02d}'
    print(f'\n=== 逐个试 register-completion (dob={dob}) ===', flush=True)
    for v in sorted(cands):
        if v.startswith('token:'):
            continue
        st, t = f._do('POST', '/api/auth/native/register-completion',
                      {'date_of_birth': dob, 'first_name': 'Kenji', 'last_name': 'Sato',
                       'tos_content_version': v, 'remember_device': True}, 'signup_home')
        typ = ''
        try:
            typ = json.loads(str(t)).get('type', '')
        except Exception:
            typ = str(t)[:40]
        print(f'  {v:<58} -> {st} {typ}', flush=True)
        if st in (200, 201):
            print('  ★★ 注册成功！', flush=True)
            print('  resp:', str(t)[:300], flush=True)
            break
        time.sleep(1)

    print('\ncookies:', [x['name'] for x in ctx.cookies()], flush=True)
    print('\n=== 打开 /api/auth/native/viewer/name ===', flush=True)
    page.goto('https://muse.ai/api/auth/native/viewer/name', wait_until='domcontentloaded', timeout=45000)
    time.sleep(14)
    print('  URL:', page.url, flush=True)
    print('  文本:', (page.inner_text('body')[:500] or '(空白)').replace('\n', ' | '), flush=True)
    page.screenshot(path=os.path.join(HERE, 'onboard_final.png'), full_page=True)
    print('邮箱:', addr, flush=True)
    ctx.close()
