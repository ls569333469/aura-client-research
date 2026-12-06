"""UI 登录探路：邮箱 -> Continue -> 验证码 -> Confirm -> dump 选账号页面。

目的：看清 account_selection 页面长什么样、有哪些可点元素、跳转链路。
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
    for _ in range(8):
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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    page.on('request', lambda r: NET.append({'m': r.method, 'url': r.url.split('?')[0],
                                            'body': (r.post_data or '')[:200]})
            if '/api/' in r.url else None)
    page.on('response', lambda r: [x.update({'status': r.status}) for x in NET
                                   if x['url'] == r.url.split('?')[0] and 'status' not in x])

    print('打开 muse.ai ...', flush=True)
    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
    time.sleep(5)

    # 注册与登录共用首页输入框：直接填邮箱 + Continue（不要先去点 Log in，那会进 aymh 模式）
    print('当前 URL:', page.url)
    inputs = page.query_selector_all('input')
    print('输入框数:', len(inputs), flush=True)
    if inputs:
        inputs[0].fill(EMAIL)
        time.sleep(1)
        btn = page.query_selector('button:has-text("Continue")')
        if not btn:
            for b in page.query_selector_all('button'):
                if 'continue' in (b.inner_text() or '').lower() and b.is_enabled():
                    btn = b
                    break
        print('Continue 按钮:', bool(btn), flush=True)
        if btn:
            btn.click()
        time.sleep(7)

    print('发码后 URL:', page.url)
    print('页面文本:', page.inner_text('body')[:300].replace('\n', ' | '), flush=True)

    code = latest_code(mail, EMAIL)
    print('码:', code, flush=True)
    if code:
        ins = page.query_selector_all('input')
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

    print('\n=== 登录后页面 ===')
    print('URL:', page.url)
    print('标题:', page.title())
    print('文本:', page.inner_text('body')[:800].replace('\n', ' | '), flush=True)
    page.screenshot(path=os.path.join(HERE, 'ui_login_stage.png'), full_page=True)

    print('\n=== 可点元素 ===')
    for el in page.query_selector_all('button, a'):
        try:
            t = (el.inner_text() or '').strip()
            if t and len(t) < 60:
                print(f'  <{el.evaluate("e=>e.tagName")}> {t}')
        except Exception:
            pass

    print('\n=== 该阶段 API ===')
    for x in NET[-15:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}")
        if x.get('body'):
            print(f'      {x["body"][:150]}')

    ctx.close()
