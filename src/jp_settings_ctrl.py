"""按 Ctrl+, 打开 Muse 设置面板，找「使用量 / 招待コード兑换」入口。"""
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
REDEEM = sys.argv[2] if len(sys.argv) > 2 else None
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []


def msgs(mail, addr):
    st, txt = mail.messages(addr, limit=10)
    try:
        return (json.loads(txt).get('data') or {}).get('messages') or []
    except Exception:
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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('jp')) as mail:
    ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()

    def on_req(r):
        if '/api/' in r.url or 'hatch' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:300]})

    def on_res(r):
        try:
            t = r.text()[:500] if ('/api/' in r.url or 'hatch' in r.url) else ''
        except Exception:
            t = ''
        for x in NET:
            if x['url'] == r.url.split('?')[0] and 'status' not in x:
                x['status'] = r.status
                x['res'] = t

    page.on('request', on_req)
    page.on('response', on_res)

    f = HarFlow(ctx, 'JP')
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': 'JP'}, 'login_home')
    time.sleep(12)
    c = code_after(mail, EMAIL, before)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': c, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    print('已登录', flush=True)

    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=60000)
    time.sleep(14)
    page.click('body')

    print('\n=== 按 Ctrl+, 打开设置 ===', flush=True)
    for keys in ('Control+Comma', 'Control+,', 'Meta+Comma'):
        try:
            page.keyboard.press(keys)
            time.sleep(5)
            body = page.inner_text('body')
            if any(k in body for k in ('一般', 'General', '使用量', 'Usage', '招待', 'アカウント', 'Account')):
                print(f'  {keys} 有效', flush=True)
                break
        except Exception as e:
            print(f'  {keys} 失败 {type(e).__name__}', flush=True)

    time.sleep(4)
    body = page.inner_text('body')
    print('  面板文本:', (body[:900] or '(空)').replace('\n', ' | '), flush=True)

    print('\n=== 面板元素 ===')
    for el in page.query_selector_all('button, a, [role="button"], input, li'):
        try:
            t = (el.inner_text() or '').strip()
            aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
            ph = el.evaluate('e=>e.placeholder') or ''
            if t or aria or ph:
                print(f'  [{el.evaluate("e=>e.tagName")}] {t[:36]!r} aria={aria[:22]!r} ph={ph[:22]!r}')
        except Exception:
            pass

    page.screenshot(path=os.path.join(HERE, 'settings_panel_ctrl.png'), full_page=True)

    # 逐项尝试进入 使用量/兑换
    for label in ('一般', 'General', '使用量', 'Usage', 'プラン', 'Plan', 'アカウント', 'Account',
                  '招待', 'Invite', '招待コード', 'Redeem', '兌換'):
        for el in page.query_selector_all('button, a, [role="button"], li'):
            try:
                t = (el.inner_text() or '').strip()
            except Exception:
                continue
            if t == label or (t.startswith(label) and len(t) < 26):
                try:
                    el.click()
                    print(f'\n>>> 点击 {label!r}', flush=True)
                    time.sleep(6)
                    b2 = page.inner_text('body')
                    print('  文本:', (b2[:700] or '') .replace('\n', ' | '), flush=True)
                    # 找输入框
                    for inp in page.query_selector_all('input'):
                        ph = (inp.evaluate('e=>e.placeholder') or '')
                        print(f'    input ph={ph[:40]!r}')
                except Exception as e:
                    print(f'  点击失败 {e}', flush=True)

    print('\n=== API ===')
    for x in NET[-25:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:230]}")
    page.screenshot(path=os.path.join(HERE, 'settings_final.png'), full_page=True)
    ctx.close()
