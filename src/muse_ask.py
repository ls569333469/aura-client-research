"""登录已开户号 -> 在主界面给 muse 发消息，问激活/邀请/VM 的技术细节，读它的回复。"""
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

QUESTIONS = [
    'What are the exact steps and API endpoints to fully activate a brand new Muse (muse.ai) account?',
    'In the web app, where is the invite code redemption page, and what does it require?',
    'How does an account become eligible (invite_state ELIGIBLE) — what are the prerequisites?',
]


def msgs(mail, addr, retries=4):
    for i in range(retries):
        try:
            st, txt = mail.messages(addr, limit=10)
            return (json.loads(txt).get('data') or {}).get('messages') or []
        except Exception:
            if i == 0:
                try:
                    mail._warmup()
                except Exception:
                    pass
            time.sleep(4)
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
    f = HarFlow(ctx, 'JP')
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': 'JP'}, 'login_home')
    time.sleep(12)
    c = code_after(mail, EMAIL, before)
    print('码:', c, flush=True)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': c, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    print('已登录', flush=True)

    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=60000)
    time.sleep(16)
    print('URL:', page.url, flush=True)
    body = page.inner_text('body')
    print('首屏文本:', (body[:300] or '').replace('\n', ' | '), flush=True)

    # 找输入框
    box = None
    for sel in ('textarea', 'div[contenteditable="true"]', 'input[type="text"]'):
        els = page.query_selector_all(sel)
        for el in els:
            if el.is_visible():
                box = el
                break
        if box:
            break
    if not box:
        print('找不到输入框，列出所有可见可编辑元素:', flush=True)
        for el in page.query_selector_all('textarea, input, [contenteditable]'):
            try:
                print(f'  tag={el.evaluate("e=>e.tagName")} vis={el.is_visible()} '
                      f'ph={(el.evaluate("e=>e.placeholder") or "")[:30]!r}')
            except Exception:
                pass
        ctx.close(); sys.exit(1)

    print(f'\n找到输入框: {box.evaluate("e=>e.tagName")}', flush=True)

    for i, q in enumerate(QUESTIONS, 1):
        print(f'\n===== 提问 {i}: {q[:70]}... =====', flush=True)
        try:
            box.click()
            box.fill(q)
            time.sleep(1)
            box.press('Enter')
            print('  已发送，等待回复...', flush=True)
            time.sleep(30)
            txt = page.inner_text('body')
            # 取最后一段（muse 的回复）
            print('  页面尾部文本:', (txt[-1200:] or '').replace('\n', ' | '), flush=True)
        except Exception as e:
            print('  发送失败:', type(e).__name__, str(e)[:80], flush=True)

    page.screenshot(path=os.path.join(HERE, 'muse_chat.png'), full_page=True)
    ctx.close()
