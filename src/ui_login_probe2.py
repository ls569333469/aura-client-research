"""UI 登录（逐字键入触发 React onChange）→ 验证码 → 选账号 → dump 页面与 API。"""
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


def dump_buttons(page, tag=''):
    print(f'--- 按钮{tag}:')
    for b in page.query_selector_all('button, a'):
        try:
            t = (b.inner_text() or '').strip()
            if t and len(t) < 70:
                print(f'    {t}  [enabled={b.is_enabled()}]')
        except Exception:
            pass


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    page.on('request', lambda r: NET.append({'m': r.method, 'url': r.url.split('?')[0],
                                            'body': (r.post_data or '')[:200]})
            if '/api/' in r.url else None)
    page.on('response', lambda r: [x.update({'status': r.status}) for x in NET
                                   if x['url'] == r.url.split('?')[0] and 'status' not in x])

    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
    time.sleep(5)
    print('URL:', page.url)

    inp = (page.query_selector('input[placeholder*="Mobile"]')
           or page.query_selector('input:not([type="hidden"])'))
    if not inp:
        print('没找到输入框'); ctx.close(); sys.exit(1)
    inp.click()
    page.keyboard.type(EMAIL, delay=30)
    time.sleep(1.5)
    print('输入框当前值:', inp.input_value(), flush=True)

    # React 受控组件兜底：用 native setter + input 事件强制更新 state
    def cont_enabled():
        for b in page.query_selector_all('button'):
            if 'continue' in (b.inner_text() or '').lower() and b.is_enabled():
                return b
        return None

    if not cont_enabled():
        print('Continue 仍 disabled，用 native setter 兜底 ...', flush=True)
        inp.evaluate("""(el, v) => {
            const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
            s.call(el, v);
            el.dispatchEvent(new Event('input', {bubbles: true}));
            el.dispatchEvent(new Event('change', {bubbles: true}));
        }""", EMAIL)
        time.sleep(1.5)
    btn = None
    for b in page.query_selector_all('button'):
        if 'continue' in (b.inner_text() or '').lower() and b.is_enabled():
            btn = b
            break
    print('Continue enabled:', bool(btn), flush=True)
    if btn:
        btn.click()
    time.sleep(8)
    print('发码后 URL:', page.url, flush=True)
    print('页面文本:', page.inner_text('body')[:250].replace('\n', ' | '), flush=True)

    sent = [x for x in NET if 'send-otp' in x['url']]
    print('send-otp 是否发出:', bool(sent), flush=True)

    code = latest_code(mail, EMAIL)
    print('码:', code, flush=True)
    if code:
        ins = page.query_selector_all('input')
        print('OTP 输入框数:', len(ins), flush=True)
        if ins:
            ins[0].click()
            page.keyboard.type(code, delay=120)
            time.sleep(2)
        for b in page.query_selector_all('button'):
            if 'confirm' in (b.inner_text() or '').lower() and b.is_enabled():
                b.click()
                print('点击 Confirm', flush=True)
                break
        time.sleep(10)

    print('\n=== 登录后 ===')
    print('URL:', page.url)
    print('标题:', page.title())
    print('文本:', page.inner_text('body')[:900].replace('\n', ' | '), flush=True)
    dump_buttons(page, '（登录后）')
    page.screenshot(path=os.path.join(HERE, 'ui_after_login.png'), full_page=True)

    print('\n=== API 全记录 ===')
    for x in NET:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}")
        if x.get('body'):
            print(f'      {x["body"][:160]}')
    ctx.close()
