"""登录 -> 点「Continue with your Meta Account」-> 进 Muse -> 找设置/邀请码入口。

关键：输入框是 React 受控组件，必须用 native setter 才能生效（这是唯一需要 UI 的地方，
      一旦拿到邀请码接口，后续就能回到纯协议）。
"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
EMAIL = sys.argv[1] if len(sys.argv) > 1 else 'user@example.com'
CC = (sys.argv[2] if len(sys.argv) > 2 else 'de').lower()
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []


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


def set_input(el, val):
    el.evaluate("""(el, v) => {
        const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
        s.call(el, v);
        el.dispatchEvent(new Event('input', {bubbles: true}));
        el.dispatchEvent(new Event('change', {bubbles: true}));
    }""", val)


def click_enabled(page, word):
    for b in page.query_selector_all('button'):
        t = (b.inner_text() or '').strip().lower()
        if word.lower() in t and b.is_enabled():
            b.click()
            return t
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    page.on('request', lambda r: NET.append({'m': r.method, 'url': r.url.split('?')[0],
                                            'body': (r.post_data or '')[:250]})
            if '/api/' in r.url else None)
    page.on('response', lambda r: [x.update({'status': r.status}) for x in NET
                                   if x['url'] == r.url.split('?')[0] and 'status' not in x])

    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
    time.sleep(6)

    inp = page.query_selector('input[placeholder*="Mobile"]')
    inp.click()
    set_input(inp, EMAIL)
    time.sleep(2)

    # 等 Continue 变 enabled（React 状态更新需要时间）
    cont = None
    for _ in range(12):
        for b in page.query_selector_all('button'):
            if (b.inner_text() or '').strip().lower() == 'continue' and b.is_enabled():
                cont = b
                break
        if cont:
            break
        time.sleep(1)
    print('Continue 可点:', bool(cont), flush=True)
    if not cont:
        print('Continue 一直不可点，退出'); ctx.close(); sys.exit(1)
    cont.click()
    time.sleep(9)

    # 确认真的进入验证码页
    body = page.inner_text('body')
    if 'enter the 6-digit code' not in body and 'code' not in body.lower():
        print('未进入验证码页，页面文本:', body[:200]); ctx.close(); sys.exit(1)
    print('已进入验证码页', flush=True)

    code = latest_code(mail, EMAIL)
    print('码:', code, flush=True)
    if code:
        ins = page.query_selector_all('input')
        print('输入框数:', len(ins), flush=True)
        if ins:
            ins[0].click()
            set_input(ins[0], code)
        time.sleep(2)
        print('点 Confirm:', click_enabled(page, 'confirm'), flush=True)
        time.sleep(10)

    print('\n=== 确认页 ===')
    print('URL:', page.url)
    print('文本:', page.inner_text('body')[:500].replace('\n', ' | '), flush=True)
    page.screenshot(path=os.path.join(HERE, 'ui_meta_account.png'), full_page=True)

    # 点「Continue」用现有 Meta 账号（不是 Create new account）
    clicked = None
    for b in page.query_selector_all('button'):
        t = (b.inner_text() or '').strip()
        if t.lower() == 'continue' and b.is_enabled():
            b.click()
            clicked = t
            break
    print('点击 Meta 账号 Continue:', clicked, flush=True)
    time.sleep(12)

    print('\n=== 进入后 ===')
    print('URL:', page.url)
    print('标题:', page.title())
    print('文本:', page.inner_text('body')[:900].replace('\n', ' | '), flush=True)
    page.screenshot(path=os.path.join(HERE, 'ui_after_meta.png'), full_page=True)

    print('\n=== 按钮 ===')
    for b in page.query_selector_all('button, a'):
        t = (b.inner_text() or '').strip()
        if t and len(t) < 60:
            print('   ', t)

    # 直接试邀请码页
    for path in ('/access/invite', '/access', '/access/waitlist'):
        try:
            page.goto('https://muse.ai' + path, wait_until='domcontentloaded', timeout=40000)
            time.sleep(6)
            print(f'\n[{path}] URL={page.url} 状态文本={page.inner_text("body")[:300].replace(chr(10), " | ")}', flush=True)
        except Exception as e:
            print(f'[{path}] err {e}')

    print('\n=== API 全记录 ===')
    for x in NET:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {x['body'][:120]}")
    ctx.close()
