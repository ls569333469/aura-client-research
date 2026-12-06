"""真实 UI 路径：点按钮走到 OTP 页 → 填码 → 观察后续页面与网络响应。

目的：验证"真实用户手动注册"是否也会在 register-completion 被 403。
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
DOMAIN = envload.get('MAIL215_DOMAIN') or None
PROXY = envload.get('PROXY') or None

NET = []


def main():
    with BrowserMail215(API_KEY, MAIL_BASE, proxy=PROXY) as mail:
        st, addr, raw = mail.create(None, None, DOMAIN)
        print(f'[0] 邮箱 {st} {addr}')
        if not addr:
            return

        ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
        page = ctx.new_page()

        def on_res(res):
            if '/api/auth/native/' in res.url:
                try:
                    body = res.text()[:260]
                except Exception:
                    body = '<no body>'
                NET.append({'status': res.status, 'url': res.url.split('?')[0], 'body': body})
                print(f'  NET {res.status} {res.url.split("?")[0]}\n      {body}')

        page.on('response', on_res)
        page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
        time.sleep(5)
        print('[1] 找输入框并填邮箱')
        page.fill('input', addr) if page.query_selector('input') else print('  无 input')
        time.sleep(1)
        btn = page.query_selector('button:has-text("Continue")')
        if not btn:
            for b in page.query_selector_all('button'):
                if 'continue' in (b.inner_text() or '').lower():
                    btn = b; break
        print('  按钮:', bool(btn))
        if btn:
            btn.click()
        time.sleep(8)
        print('  当前 URL:', page.url)
        html = page.content()
        print('  页面片段:', html[:600].replace('\n', ' ')[:600])

        print('[2] 等待 OTP 输入区并取码')
        code, _ = mail.wait_code(addr, max_wait=200)
        print('  码 =', code)
        if not code:
            ctx.close(); return

        inputs = page.query_selector_all('input')
        print('  可见 input 数:', len(inputs))
        # OTP 常见交互：聚焦首框后逐字键入（自动跳到下一格）
        try:
            if inputs:
                inputs[0].click()
                page.keyboard.type(code, delay=120)
            time.sleep(2)
            # 校验是否填满
            vals = [i.input_value() for i in page.query_selector_all('input')]
            print('  当前输入值:', vals)
        except Exception as e:
            print('  填码异常:', e)
        time.sleep(1)
        clicked = False
        for b in page.query_selector_all('button'):
            txt = (b.inner_text() or '').strip().lower()
            if 'confirm' in txt and b.is_enabled():
                print('  点按钮:', b.inner_text()[:30])
                b.click(); clicked = True; break
        if not clicked:
            print('  Confirm 不可点（可能码没填全）')
        time.sleep(10)
        print('  提交后 URL:', page.url)
        print('  提交后标题:', page.title())
        html2 = page.content()
        open('ui_after_otp.html', 'w', encoding='utf-8').write(html2)
        print('  页面已存 ui_after_otp.html')
        print('  页面文本片段:', page.inner_text('body')[:800].replace('\n', ' | '))
        page.screenshot(path='ui_after_otp.png', full_page=True)
        print('\n=== 网络摘要 ===')
        for x in NET[-8:]:
            print(x['status'], x['url'])
        ctx.close()


if __name__ == '__main__':
    main()
