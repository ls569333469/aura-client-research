"""严格取新码 -> 成功登录 -> 打开 /api/auth/native/viewer/name，看是否是"给 agent 起名字"页面。"""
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'us').lower()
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


def latest_code(ms):
    for m in sorted(ms, key=lambda x: x.get('createdAt') or '', reverse=True):
        mm = re.search(r'(\d{6})', m.get('subject') or '')
        if mm:
            return mm.group(1), m.get('createdAt')
    return None, None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()
    page.on('request', lambda r: NET.append((r.method, r.url.split('?')[0])) if '/api/' in r.url else None)

    f = HarFlow(ctx, CC.upper())
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, t = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print(f'send-otp: {st}', flush=True)
    time.sleep(16)
    code, ts = latest_code(msgs(mail, EMAIL))
    print(f'最新码: {code} @ {ts}', flush=True)

    st, t = f._do('POST', '/api/auth/native/confirm-otp',
                  {'otp_code': code, 'remember_device': True,
                   'supports_muse_link_transparency': True,
                   'security_key_related_origins': True}, 'login_home')
    print(f'confirm-otp: {st}  {str(t)[:160]}', flush=True)
    if st not in (200, 201):
        print('确认失败，退出'); ctx.close(); sys.exit(1)

    st, t = f._do('POST', '/api/auth/native/select-account',
                  {'account_id': '0', 'remember_device': True,
                   'security_key_related_origins': True}, 'login_home')
    print(f'select-account: {st}  {str(t)[:160]}', flush=True)
    print('cookies:', [x['name'] for x in ctx.cookies()], flush=True)
    if 'hatch_sess' not in [x['name'] for x in ctx.cookies()]:
        print('无 hatch_sess，session 未建立'); ctx.close(); sys.exit(1)

    # 关键：打开 viewer/name 页面
    print('\n=== 打开 /api/auth/native/viewer/name ===', flush=True)
    NET.clear()
    page.goto('https://muse.ai/api/auth/native/viewer/name', wait_until='domcontentloaded', timeout=45000)
    time.sleep(14)
    print('  final URL:', page.url, flush=True)
    body = page.inner_text('body')
    print('  文本:', (body[:600] or '(空白)').replace('\n', ' | '), flush=True)
    for el in page.query_selector_all('input, textarea, button'):
        try:
            t2 = (el.inner_text() or '').strip()
            ph = el.evaluate('e=>e.placeholder') or ''
            aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
            if t2 or ph or aria:
                print(f'  · [{el.evaluate("e=>e.tagName")}] {t2[:30]!r} ph={ph[:26]!r} aria={aria[:18]!r}')
        except Exception:
            pass
    print('  本页 API:', [f'{m} {u.replace("https://muse.ai","")}' for m, u in NET[:10]], flush=True)
    page.screenshot(path=os.path.join(HERE, 'viewer_name_page.png'), full_page=True)

    # 也试 / 和 /chat，看是否进主界面
    for p in ('/', '/chat'):
        print(f'\n=== 打开 {p} ===', flush=True)
        NET.clear()
        page.goto('https://muse.ai' + p, wait_until='domcontentloaded', timeout=45000)
        time.sleep(12)
        print('  final URL:', page.url, flush=True)
        b2 = page.inner_text('body')
        print('  文本:', (b2[:350] or '(空白)').replace('\n', ' | '), flush=True)
        kws = ['你想叫我什么', 'What should I call', '名前', '起名', '設定', 'チャット']
        hit = [k for k in kws if k in b2]
        if hit:
            print(f'  ★ 命中: {hit}', flush=True)
        page.screenshot(path=os.path.join(HERE, f'loginpg_{p.strip("/") or "root"}.png'), full_page=True)
    ctx.close()
