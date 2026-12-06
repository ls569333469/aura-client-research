"""用真实浏览器 profile（优先 Edge，因 Chrome 被占用）打开 muse.ai，检查是否已有登录态，
若有直接进 /access/invite 看能否用邀请码。
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from playwright.sync_api import sync_playwright

EDGE = os.path.expanduser(r'~\AppData\Local\Microsoft\Edge\User Data')
CHROME = os.path.expanduser(r'~\AppData\Local\Google\Chrome\User Data')
TARGET = 'https://muse.ai/access/invite'

for name, prof, channel in (('Edge', EDGE, 'msedge'), ('Chrome', CHROME, 'chrome')):
    if not os.path.exists(prof):
        print(f'[{name}] profile 不存在，跳过')
        continue
    print(f'\n=== 用 {name} profile 打开 ===', flush=True)
    try:
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=prof, channel=channel, headless=True,
                args=['--disable-blink-features=AutomationControlled'],
                locale='en-US', viewport={'width': 1440, 'height': 900})
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
            time.sleep(6)
            print('  首页 URL:', page.url)
            txt = page.inner_text('body')[:300].replace('\n', ' | ')
            logged_in = 'Log in or create' not in txt and 'Log in' not in txt[:120]
            print('  是否已登录:', logged_in, flush=True)
            print('  文本:', txt, flush=True)

            page.goto(TARGET, wait_until='domcontentloaded', timeout=45000)
            time.sleep(10)
            print('  access/invite URL:', page.url)
            body = page.inner_text('body')
            print('  文本:', body[:500].replace('\n', ' | '), flush=True)
            page.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                              f'profile_{name.lower()}.png'), full_page=True)
            ctx.close()
    except Exception as e:
        print(f'  [{name}] 启动失败: {type(e).__name__} {str(e)[:200]}', flush=True)
