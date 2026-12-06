"""用邀请链接直接注册：全程在 /invite/<code> 页面内完成注册，看是否自带邀请码上下文。

这才是"刷邀请"的正确入口（而不是事后填码）。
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
CODE = sys.argv[1] if len(sys.argv) > 1 else '0I2IH2'
CC = (sys.argv[2] if len(sys.argv) > 2 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []


def set_val(el, v):
    el.click()
    el.evaluate("""(el, v) => {
        const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
        s.call(el, v);
        el.dispatchEvent(new Event('input',{bubbles:true}));
        el.dispatchEvent(new Event('change',{bubbles:true}));
    }""", v)
    time.sleep(1.5)


def press(page, *words):
    for b in page.query_selector_all('button'):
        try:
            t = (b.inner_text() or '').strip().lower()
        except Exception:
            continue
        if any(w == t for w in words) or any(w in t for w in words):
            if b.is_visible() and b.is_enabled():
                b.click()
                return t
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    # 新建邮箱
    st, addr, raw = mail.create(None, None, None)
    print(f'新邮箱: {st} {addr}', flush=True)
    if not addr:
        print('建邮箱失败'); sys.exit(1)

    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()

    def on_req(r):
        if '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:350]})

    def on_res(r):
        try:
            t = r.text()[:400] if '/api/' in r.url else ''
        except Exception:
            t = ''
        for x in NET:
            if x['url'] == r.url.split('?')[0] and 'status' not in x:
                x['status'] = r.status
                x['res'] = t

    page.on('request', on_req)
    page.on('response', on_res)

    # ★ 直接从邀请链接进入
    print(f'\n=== 1) 打开邀请链接 /invite/{CODE} ===', flush=True)
    page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=45000)
    time.sleep(8)
    print('  URL:', page.url)
    print('  文本:', page.inner_text('body')[:300].replace('\n', ' | '), flush=True)

    # 记录 localStorage/sessionStorage 里是否存了邀请码
    try:
        ls = page.evaluate("""() => {
            const o = {};
            for (const k of Object.keys(localStorage)) if (/invit|code|ref/i.test(k)) o['ls:'+k] = localStorage[k].slice(0,80);
            for (const k of Object.keys(sessionStorage)) if (/invit|code|ref/i.test(k)) o['ss:'+k] = sessionStorage[k].slice(0,80);
            return o;
        }""")
        print('  本地存储里的邀请痕迹:', ls, flush=True)
    except Exception as e:
        print('  读取存储失败:', e)

    # 2) 在这个页面直接注册（填邮箱）
    print('\n=== 2) 页面内填邮箱注册 ===', flush=True)
    inp = page.query_selector('input[placeholder*="Mobile"]') or page.query_selector('input')
    if not inp:
        print('  没找到输入框，退出'); ctx.close(); sys.exit(1)
    set_val(inp, addr)
    print('  已填:', inp.input_value(), flush=True)
    r = press(page, 'continue')
    print('  点 Continue:', r, flush=True)
    time.sleep(10)
    print('  URL:', page.url)
    print('  文本:', page.inner_text('body')[:350].replace('\n', ' | '), flush=True)

    # 3) 取码并填
    print('\n=== 3) 取验证码 ===', flush=True)
    code, subj = mail.wait_code(addr, max_wait=200)
    print('  码:', code, '|', subj, flush=True)
    if code:
        ins = page.query_selector_all('input')
        if ins:
            set_val(ins[0], code)
        r = press(page, 'confirm', 'continue')
        print('  点确认:', r, flush=True)
        time.sleep(12)
        print('  URL:', page.url)
        print('  文本:', page.inner_text('body')[:400].replace('\n', ' | '), flush=True)

        # 4) 若出现"填名字/生日"则继续
        body = page.inner_text('body')
        if 'First name' in body or 'birthday' in body.lower():
            print('\n=== 4) 填名字+生日 ===', flush=True)
            inputs = page.query_selector_all('input')
            if len(inputs) >= 2:
                set_val(inputs[0], 'Yuki')
                set_val(inputs[1], 'Tanaka')
            sels = page.query_selector_all('select')
            if len(sels) >= 3:
                try:
                    page.select_option('select >> nth=0', index=5)
                    page.select_option('select >> nth=1', index=14)
                    page.select_option('select >> nth=2', value='1990')
                except Exception as e:
                    print('  选生日失败:', e)
            time.sleep(1)
            r = press(page, 'confirm', 'continue', 'create')
            print('  提交:', r, flush=True)
            time.sleep(15)
            print('  URL:', page.url)
            print('  文本:', page.inner_text('body')[:600].replace('\n', ' | '), flush=True)

    page.screenshot(path=os.path.join(HERE, f'invite_register_{CODE}.png'), full_page=True)
    print('\n=== API 清单 ===')
    for x in NET[-20:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:200]}")
    print('\n邮箱:', addr)
    ctx.close()
