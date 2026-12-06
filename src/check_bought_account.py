"""验证买来的账号：登录 -> 从他们的收件链接读码 -> 查 /api/hatch/access 看是否免 checkpoint。

参数：
  python check_bought_account.py <email> <inbox_url> [region]
"""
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
INBOX = sys.argv[2] if len(sys.argv) > 2 else 'https://inbox.example.com/m/<REDACTED>'
CC = (sys.argv[3] if len(sys.argv) > 3 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))


def read_code_from_inbox(page, tries=10):
    """打开他们的收件链接，抓最新 6 位验证码。"""
    for i in range(tries):
        try:
            page.goto(INBOX, wait_until='domcontentloaded', timeout=45000)
            time.sleep(4)
            txt = page.inner_text('body')
            # 优先抓 "code NNNNNN"
            m = re.search(r'code\s+(\d{6})', txt, re.I)
            if m:
                return m.group(1), txt[:200]
            # 再抓任何 6 位数字
            m = re.findall(r'\b(\d{6})\b', txt)
            if m:
                return m[0], txt[:200]
            # 可能是列表页，点第一封
            for el in page.query_selector_all('a, div[role="button"], li'):
                t = (el.inner_text() or '').strip()
                if 'code' in t.lower() or 'muse' in t.lower() or 'meta' in t.lower():
                    el.click()
                    time.sleep(4)
                    txt2 = page.inner_text('body')
                    m2 = re.search(r'code\s+(\d{6})', txt2, re.I) or re.search(r'\b(\d{6})\b', txt2)
                    if m2:
                        return m2.group(1), txt2[:200]
                    break
        except Exception as e:
            print(f'  读收件失败({i+1}): {type(e).__name__}', flush=True)
        time.sleep(5)
    return None, None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    f = HarFlow(ctx, CC.upper())

    print(f'=== 账号 {EMAIL} ===', flush=True)
    print('=== 1) 发码 ===', flush=True)
    f._do('GET', '/api/consent/status')
    st, txt = f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('  send-otp:', st, txt[:150] if isinstance(txt, str) else '', flush=True)

    print('=== 2) 打开他们的收件箱读码 ===', flush=True)
    time.sleep(8)
    code, page_txt = read_code_from_inbox(page)
    print('  码:', code, flush=True)
    if page_txt:
        print('  收件页文本:', page_txt.replace('\n', ' | ')[:180], flush=True)

    if not code:
        # 兜底：直接读邮件正文区域
        try:
            print('  兜底：抓整页文本', flush=True)
            page.goto(INBOX, wait_until='domcontentloaded', timeout=45000)
            time.sleep(6)
            t = page.inner_text('body')
            print('  全文:', t[:400].replace('\n', ' | '), flush=True)
            m = re.search(r'\b(\d{6})\b', t)
            code = m.group(1) if m else None
            print('  兜底码:', code, flush=True)
        except Exception as e:
            print('  兜底失败', e, flush=True)

    if not code:
        print('没取到码，退出'); ctx.close(); sys.exit(1)

    print('=== 3) 确认码 ===', flush=True)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('  confirm-otp:', st, str(txt)[:250], flush=True)

    print('=== 4) 选账号 ===', flush=True)
    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('  select-account:', st, str(txt)[:250], flush=True)
    print('  cookies:', [c['name'] for c in ctx.cookies()], flush=True)

    print('=== 5) 关键判定：hatch/access ===', flush=True)
    st, txt = f._do('GET', '/api/hatch/access')
    print('  hatch/access:', st, str(txt)[:300], flush=True)

    st2, txt2 = f._do('GET', '/api/hatch/activation_statuses')
    print('  activation_statuses:', st2, str(txt2)[:400], flush=True)

    if st == 200:
        print('\n★ 判定：**这个号免 checkpoint**（买来的号是已认证的）→ 买号可用于刷邀请', flush=True)
    elif 'checkpointRequired' in str(txt):
        print('\n★ 判定：**这个号也要人脸验证** → 买号不能直接用于刷邀请', flush=True)
    else:
        print(f'\n★ 判定：其他状态 {st}', flush=True)

    page.screenshot(path=os.path.join(HERE, 'bought_account.png'), full_page=True)
    ctx.close()
