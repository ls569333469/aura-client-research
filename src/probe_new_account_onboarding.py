"""全新号注册完成后立刻打开 /api/auth/native/viewer/name，验证能否进入"起名字"onboarding。

复用 region_batch_v2 的注册步骤，但在自己的 ctx 内保留 session，注册完直接开页面。
"""
import json, os, re, sys, time, random, secrets

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for
import region_batch_v2 as rb

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
CC = (sys.argv[1] if len(sys.argv) > 1 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []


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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    # 1) 新邮箱
    st, addr, raw = mail.create(None, None, None)
    print(f'新邮箱: {st} {addr}', flush=True)

    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()
    page.on('request', lambda r: NET.append((r.method, r.url.split('?')[0])) if '/api/' in r.url else None)

    f = HarFlow(ctx, CC.upper())
    print('\n=== 注册 ===', flush=True)
    f._do('GET', '/api/consent/status')
    st, t = f._do('POST', '/api/auth/native/restart')
    print('restart:', st, flush=True)
    st, t = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': addr, 'region': CC.upper()}, 'signup_home')
    print('send-otp:', st, str(t)[:120], flush=True)
    code, subj = mail.wait_code(addr, max_wait=240)
    print('注册码:', code, '|', subj, flush=True)
    if not code:
        print('取码失败'); ctx.close(); sys.exit(1)

    st, t = f._do('POST', '/api/auth/native/confirm-otp',
                  {'otp_code': code, 'remember_device': True,
                   'supports_muse_link_transparency': True,
                   'security_key_related_origins': True}, 'signup_home')
    print('confirm-otp:', st, str(t)[:160], flush=True)
    tos_ver = ''
    try:
        tos_ver = (json.loads(str(t)).get('tos') or {}).get('content_version') or ''
    except Exception:
        pass
    print('tos_content_version:', tos_ver, flush=True)

    # register-completion
    year = 1995
    month = random.randint(1, 12)
    day = random.randint(1, 28)
    dob = f'{year}-{month:02d}-{day:02d}'
    first, last = 'Kenji', 'Sato'
    st, t = f._do('POST', '/api/auth/native/register-completion',
                  {'date_of_birth': dob, 'first_name': first, 'last_name': last,
                   'tos_content_version': tos_ver,
                   'remember_device': True}, 'signup_home')
    print('register-completion:', st, flush=True)
    print('  resp:', str(t)[:300], flush=True)
    print('cookies:', [x['name'] for x in ctx.cookies()], flush=True)

    # 2) 立刻打开 onboarding 页面
    for path in ('/api/auth/native/viewer/name', '/', '/chat'):
        print(f'\n=== 打开 {path} ===', flush=True)
        NET.clear()
        try:
            page.goto('https://muse.ai' + path, wait_until='domcontentloaded', timeout=45000)
            time.sleep(13)
            print('  final URL:', page.url, flush=True)
            body = page.inner_text('body')
            print('  文本:', (body[:500] or '(空白)').replace('\n', ' | '), flush=True)
            kws = ['你想叫我什么', 'What should I call', '名前', '起名', 'エージェント',
                   '設定', 'チャット', 'Log in']
            hit = [k for k in kws if k in body]
            if hit:
                print(f'  ★ 命中: {hit}', flush=True)
            for el in page.query_selector_all('input, textarea'):
                try:
                    ph = el.evaluate('e=>e.placeholder') or ''
                    if ph:
                        print(f'  输入框 ph={ph[:36]!r}')
                except Exception:
                    pass
            page.screenshot(path=os.path.join(HERE, f'newonb_{path.strip("/").replace("/","_") or "root"}.png'),
                            full_page=True)
        except Exception as e:
            print('  err', type(e).__name__, flush=True)
    print('\n邮箱:', addr)
    ctx.close()
