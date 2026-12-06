"""用买来的号直接兑现邀请码：登录 -> POST /api/hatch/invite_code/redeem {"code": "..."}。

这是"买号能否刷邀请"的最终验证。
"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for, BASE

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
EMAIL = sys.argv[1] if len(sys.argv) > 1 else 'user@example.com'
INBOX = sys.argv[2] if len(sys.argv) > 2 else 'https://inbox.example.com/m/<REDACTED>'
CODE = sys.argv[3] if len(sys.argv) > 3 else '0I2IH2'
CC = (sys.argv[4] if len(sys.argv) > 4 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))


def read_code(page, tries=8):
    for _ in range(tries):
        try:
            page.goto(INBOX, wait_until='domcontentloaded', timeout=45000)
            time.sleep(4)
            t = page.inner_text('body')
            m = re.search(r'code\s+(\d{6})', t, re.I) or re.search(r'\b(\d{6})\b', t)
            if m:
                return m.group(1)
        except Exception:
            pass
        time.sleep(4)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    f = HarFlow(ctx, CC.upper())

    print(f'=== 号: {EMAIL}  邀请码: {CODE} ===', flush=True)
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, _ = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('send-otp:', st, flush=True)
    time.sleep(8)
    code = read_code(page)
    print('邮箱码:', code, flush=True)
    if not code:
        print('取码失败'); ctx.close(); sys.exit(1)

    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, str(txt)[:200], flush=True)

    sess = {}
    try:
        sess = json.loads(txt).get('auth_meta_session') or {}
    except Exception:
        pass
    print('frl_account_id:', sess.get('frl_account_id'), flush=True)
    ck = {c['name']: c['value'] for c in ctx.cookies()}
    print('cookies:', sorted(ck.keys()), flush=True)

    # 直接兑现邀请码
    print(f'\n=== POST /api/hatch/invite_code/redeem {{"code":"{CODE}"}} ===', flush=True)
    st, txt = f._do('POST', '/api/hatch/invite_code/redeem', {'code': CODE}, 'login_home')
    print('  ->', st, str(txt)[:400], flush=True)

    # 备用：直连 hatch-api（带 frl token / cookie）
    if st >= 400:
        print('\n=== 备用：直连 hatch-api ===', flush=True)
        tok = sess.get('frl_access_token') or ''
        ckhdr = '; '.join(f'{k}={v}' for k, v in ck.items())
        import urllib.request
        for mode, h in (('cookie', {'Cookie': ckhdr}),
                        ('bearer', {'Authorization': f'Bearer {tok}'})):
            req = urllib.request.Request(
                'https://hatch-api.meta.ai/hatch/invite_code/redeem',
                data=json.dumps({'code': CODE}).encode(),
                headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                         'User-Agent': 'Mozilla/5.0', **h}, method='POST')
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    print(f'  [{mode}] {r.status} {r.read()[:300]}', flush=True)
            except Exception as e:
                print(f'  [{mode}] {type(e).__name__} {str(e)[:120]}', flush=True)

    # 再看激活状态
    print('\n=== /api/hatch/activation_statuses ===', flush=True)
    st, txt = f._do('GET', '/api/hatch/activation_statuses')
    print('  ->', st, str(txt)[:400], flush=True)

    print('\n=== 打开 /invite/' + CODE + ' ===', flush=True)
    page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=45000)
    time.sleep(12)
    print('  URL:', page.url)
    print('  文本:', page.inner_text('body')[:600].replace('\n', ' | '), flush=True)
    page.screenshot(path=os.path.join(HERE, 'bought_redeem.png'), full_page=True)
    ctx.close()
