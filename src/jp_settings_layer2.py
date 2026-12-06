"""进设置面板：点侧栏 設定 -> 再点菜单里的 設定 -> 找「使用量 / 招待コード兑换」。"""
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


def show(page, tag):
    print(f'\n--- {tag} ---', flush=True)
    try:
        print('  文本:', (page.inner_text('body')[:800] or '(空)').replace('\n', ' | '), flush=True)
    except Exception:
        pass
    for el in page.query_selector_all('button, a, [role="button"], input'):
        try:
            t = (el.inner_text() or '').strip()
            aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
            ph = el.evaluate('e=>e.placeholder') or ''
            if (t or aria or ph) and len(str(t)) < 40:
                print(f'  [{el.evaluate("e=>e.tagName")}] {str(t)[:32]!r} aria={aria[:20]!r} ph={ph[:20]!r}')
        except Exception:
            pass


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('jp')) as mail:
    ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()

    def on_req(r):
        if '/hatch' in r.url or '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:250]})

    def on_res(r):
        try:
            t = r.text()[:450] if ('/hatch' in r.url or '/api/' in r.url) else ''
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
    time.sleep(15)

    # 1) 点侧栏 設定
    for el in page.query_selector_all('[aria-label="設定"], [aria-label="Settings"]'):
        try:
            el.click(); print('点 侧栏設定', flush=True); break
        except Exception:
            pass
    time.sleep(5)

    # 2) 点菜单里的 設定（文本含"設定"的第二项）
    menu_items = []
    for el in page.query_selector_all('button, a, [role="button"]'):
        t = (el.inner_text() or '').strip()
        if '設定' in t or 'Settings' in t:
            menu_items.append(el)
    print(f'找到含"設定"的项: {len(menu_items)}', flush=True)
    if len(menu_items) >= 1:
        try:
            menu_items[-1].click()
            print('点 菜单設定', flush=True)
            time.sleep(7)
            show(page, '设置面板')
        except Exception as e:
            print('点击失败', e, flush=True)

    # 3) 设置面板里的分页
    for label in ('一般', 'General', '使用量', 'Usage', 'プラン', 'Plan', '招待', 'Invite'):
        for el in page.query_selector_all('button, a, [role="button"], li, div[role="tab"]'):
            try:
                t = (el.inner_text() or '').strip()
            except Exception:
                continue
            if label in t and len(t) < 30:
                try:
                    el.click(); print(f'\n>>> 点 {label!r}', flush=True)
                    time.sleep(5)
                    show(page, f'{label} 面板')
                    break
                except Exception:
                    pass

    print('\n=== API ===')
    for x in NET[-25:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:250]}")
    page.screenshot(path=os.path.join(HERE, 'settings_layer2.png'), full_page=True)
    ctx.close()
