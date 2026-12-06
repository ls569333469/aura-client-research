"""真实 UI 全流程：填邮箱 → 点 Continue → 填 OTP → 填名字/生日 → 提交 → 抓 register-completion。

目的：拿真实前端提交的完整字段与最终状态码，和我们纯协议版逐字段对比。
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
PROXY = envload.get('PROXY') or None
FIRST = envload.get('MUSE_FIRST', 'Yuki')
LAST = envload.get('MUSE_LAST', 'Tanaka')

REQ = []


def main():
    with BrowserMail215(API_KEY, MAIL_BASE, proxy=PROXY) as mail:
        st, addr, raw = mail.create(None, None, None)
        print(f'[0] 邮箱 {st} {addr}')
        if not addr:
            return
        ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
        page = ctx.new_page()

        def on_req(r):
            if '/api/' in r.url and r.method == 'POST':
                REQ.append({'url': r.url.split('?')[0], 'body': (r.post_data or '')[:800],
                            'headers': dict(r.headers)})

        def on_res(res):
            if '/api/auth/native/' in res.url:
                try:
                    b = res.text()[:300]
                except Exception:
                    b = '<no body>'
                print(f'  NET {res.status} {res.url.split("?")[0]}\n      {b}')

        page.on('request', on_req)
        page.on('response', on_res)
        page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
        time.sleep(5)

        print('[1] 填邮箱 → Continue')
        page.fill('input', addr)
        time.sleep(1)
        page.click('button:has-text("Continue")')
        time.sleep(8)

        print('[2] 取码并填 OTP')
        code, _ = mail.wait_code(addr, max_wait=200)
        print('  码 =', code)
        if not code:
            ctx.close(); return
        page.query_selector_all('input')[0].click()
        page.keyboard.type(code, delay=120)
        time.sleep(2)
        for b in page.query_selector_all('button'):
            if 'confirm' in (b.inner_text() or '').lower() and b.is_enabled():
                b.click(); break
        time.sleep(8)
        print('  当前页面文本:', page.inner_text('body')[:300].replace('\n', ' | '))

        print('[3] 填名字 + 生日 + 提交（最后一步）')
        inputs = page.query_selector_all('input')
        print('  input 数:', len(inputs))
        if len(inputs) >= 2:
            inputs[0].fill(FIRST)
            inputs[1].fill(LAST)
        selects = page.query_selector_all('select')
        print('  select 数:', len(selects))
        try:
            if len(selects) >= 3:
                page.select_option('select >> nth=0', index=5)      # Month = June
                page.select_option('select >> nth=1', index=14)     # Day = 15
                page.select_option('select >> nth=2', value='1990') # Year
        except Exception as e:
            print('  选生日异常:', e)
        time.sleep(1)

        # 找提交按钮：可能是 Confirm / Continue / Create
        submitted = False
        for b in page.query_selector_all('button'):
            t = (b.inner_text() or '').strip().lower()
            if t in ('confirm', 'continue', 'create account', 'create') and b.is_enabled():
                print('  点按钮:', b.inner_text()[:40])
                b.click(); submitted = True; break
        if not submitted:
            print('  没找到可点的提交按钮，兜底点最后一个 enabled 按钮')
            btns = [b for b in page.query_selector_all('button') if b.is_enabled()]
            if btns:
                btns[-1].click()
        time.sleep(12)

        print('\n=== 提交后 ===')
        print('  URL:', page.url)
        print('  文本:', page.inner_text('body')[:600].replace('\n', ' | '))
        page.screenshot(path='ui_final.png', full_page=True)

        print('\n=== 真实前端发出的请求 body ===')
        for r in REQ:
            print('---', r['url'])
            print('    hdr:', json.dumps(r['headers'], ensure_ascii=False))
            print('    body:', r['body'])
        open('ui_final_requests.json', 'w', encoding='utf-8').write(
            json.dumps(REQ, ensure_ascii=False, indent=1))
        ctx.close()


if __name__ == '__main__':
    main()
