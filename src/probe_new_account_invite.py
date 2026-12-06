"""决定性实验：新建一个号 -> 立即登录 -> 打开 /invite/<code>，看新号能否用邀请码。

新号是最贴近"加入后 48 小时内"场景的状态（未激活、entitlement 未通过）。
"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for
from region_batch_v2 import run_account

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
CC = (sys.argv[1] if len(sys.argv) > 1 else 'us').lower()
CODE = sys.argv[2] if len(sys.argv) > 2 else '0I2IH2'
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


def code_after(mail, addr, after):
    for _ in range(12):
        for m in sorted(msgs(mail, addr), key=lambda x: x.get('createdAt') or '', reverse=True):
            ts = m.get('createdAt') or ''
            if after and ts <= after:
                break
            mm = re.search(r'(\d{6})', m.get('subject') or '')
            if mm:
                return mm.group(1)
        time.sleep(6)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()

    def on_req(r):
        if '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:300]})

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

    # 1) 新建号
    print('=== 1) 建新号 ===', flush=True)
    row = run_account(mail, CC, 1, 3)
    print('  register:', row.get('register'), '->', row.get('result'), flush=True)
    addr = row.get('addr')
    if row.get('result') != 'OK':
        print('  建号失败，退出'); ctx.close(); sys.exit(1)
    print('  新号:', addr, ' acct:', row.get('acct'), flush=True)

    # 2) 登录（同一 context）
    print('\n=== 2) 登录新号 ===', flush=True)
    f = HarFlow(ctx, CC.upper())
    before = newest(msgs(mail, addr))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, _ = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': addr, 'region': CC.upper()}, 'login_home')
    print('  send-otp:', st, flush=True)
    time.sleep(12)
    c2 = code_after(mail, addr, before)
    print('  码:', c2, flush=True)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': c2, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('  confirm-otp:', st, txt[:200], flush=True)
    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('  select-account:', st, flush=True)

    st, txt = f._do('POST', '/api/auth/check', {})
    print('  /api/auth/check:', st, txt[:200], flush=True)

    # 3) 打开邀请链接
    print(f'\n=== 3) 打开 /invite/{CODE} ===', flush=True)
    page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=45000)
    time.sleep(15)
    print('  URL:', page.url)
    print('  文本:', page.inner_text('body')[:800].replace('\n', ' | '), flush=True)
    for el in page.query_selector_all('input, textarea'):
        try:
            print('  input:', el.evaluate('e=>({ph:e.placeholder,type:e.type})'))
        except Exception:
            pass
    for b in page.query_selector_all('button'):
        t = (b.inner_text() or '').strip()
        if t:
            print('  button:', t[:50], 'enabled=', b.is_enabled())
    page.screenshot(path=os.path.join(HERE, f'newacct_invite_{CODE}.png'), full_page=True)

    print('\n=== API ===')
    for x in NET[-18:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:200]}")
    ctx.close()
