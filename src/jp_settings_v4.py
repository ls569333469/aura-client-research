"""设置面板攻坚 v4：点侧栏設定 -> 用文本定位菜单里的「設定」项 -> 展开设置 -> 找兑换。"""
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


def dump(page, tag, max_el=40):
    print(f'\n### {tag}', flush=True)
    try:
        print('  TEXT:', (page.inner_text('body')[:700] or '(empty)').replace('\n', ' | '), flush=True)
    except Exception:
        pass
    n = 0
    for el in page.query_selector_all('button, a, [role="button"], [role="tab"], [role="dialog"] div, input'):
        try:
            t = (el.inner_text() or '').strip()
            aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
            ph = el.evaluate('e=>e.placeholder') or ''
            if (t or aria or ph) and len(str(t)) < 44:
                print(f'  · {t[:38]!r} aria={aria[:18]!r} ph={ph[:18]!r}')
                n += 1
                if n >= max_el:
                    break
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

    # 点侧栏設定，打开快捷菜单
    try:
        page.click('[aria-label="設定"]', timeout=10000)
        print('已点侧栏設定', flush=True)
    except Exception as e:
        print('点击失败', type(e).__name__, flush=True)
    time.sleep(4)

    # 用文本定位菜单里的 設定（排除 aria）
    clicked = None
    for sel in ('text=設定', 'div:has-text("設定")', '[role="menuitem"]'):
        try:
            loc = page.locator(sel).last
            if loc.count() > 0:
                loc.click(timeout=8000)
                clicked = sel
                print(f'用选择器 {sel} 点击成功', flush=True)
                break
        except Exception as e:
            print(f'  {sel} 失败 {type(e).__name__}', flush=True)
    time.sleep(7)
    dump(page, '点击后')

    # 若出现对话框，dump 其内容
    for dlg in page.query_selector_all('[role="dialog"]'):
        try:
            print('\n--- DIALOG ---', flush=True)
            print('  TEXT:', (dlg.inner_text()[:600] or '').replace('\n', ' | '), flush=True)
            for el in dlg.query_selector_all('button, a, [role="tab"], input'):
                t = (el.inner_text() or '').strip()
                aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
                ph = el.evaluate('e=>e.placeholder') or ''
                print(f'    · {t[:36]!r} aria={aria[:18]!r} ph={ph[:18]!r}')
        except Exception:
            pass

    # 尝试键盘快捷键
    print('\n=== 试 Ctrl+, （应用内快捷键）===', flush=True)
    page.click('body')
    for k in ('Control+Comma', 'Control+,'):
        try:
            page.keyboard.press(k)
            time.sleep(4)
            body = page.inner_text('body')
            if any(x in body for x in ('一般', 'General', '使用量', 'Usage')):
                print(f'  {k} -> 出现设置面板', flush=True)
                dump(page, f'{k} 后面板')
                break
            else:
                print(f'  {k} 无变化', flush=True)
        except Exception as e:
            print(f'  {k} 异常 {type(e).__name__}', flush=True)

    # 再试 招待 按钮（可能打开邀请面板）
    print('\n=== 试 招待 按钮 ===', flush=True)
    try:
        page.click('[aria-label="招待"]', timeout=8000)
        time.sleep(7)
        dump(page, '招待后')
    except Exception as e:
        print('  招待失败', type(e).__name__, flush=True)

    print('\n=== 邀请/激活 API ===')
    for x in NET:
        if any(k in x['url'].lower() for k in ('invite', 'activation', 'vm', 'usage', 'plan')):
            print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:250]}")

    page.screenshot(path=os.path.join(HERE, 'settings_v4.png'), full_page=True)
    ctx.close()
