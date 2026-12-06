"""单账号体检：是否已开户(has_muse_account) / 邀请资格(invite_state) / 是否有 VM。"""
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'jp').lower()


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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    print(f'=== {EMAIL} ({CC.upper()}) ===', flush=True)
    ms = msgs(mail, EMAIL)
    print(f'  历史邮件: {len(ms)}', flush=True)
    for m in sorted(ms, key=lambda x: x.get('createdAt') or '', reverse=True)[:4]:
        print(f'    {m.get("createdAt")} | {(m.get("subject") or "")[:50]}')

    ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1366, 'height': 900},
                                   ignore_https_errors=True)
    f = HarFlow(ctx, CC.upper())
    before = newest(ms)
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, txt = f._do('POST', '/api/auth/native/send-otp',
                    {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print(f'  send-otp: {st}', flush=True)
    print(f'    {str(txt)[:220]}', flush=True)
    hma = False
    try:
        hma = bool(json.loads(str(txt)).get('has_muse_account'))
    except Exception:
        pass
    print(f'  ★ has_muse_account = {hma}', flush=True)

    time.sleep(12)
    code = code_after(mail, EMAIL, before)
    print(f'  取码: {code}', flush=True)
    if not code:
        print('  取码失败，退出'); ctx.close(); sys.exit(1)

    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    body = str(txt)
    print(f'  confirm-otp: {st}  {body[:200]}', flush=True)
    print(f'  cookies: {[x["name"] for x in ctx.cookies()]}', flush=True)

    for p in ('/api/hatch/access', '/api/hatch/invite', '/api/hatch/activation_statuses'):
        st, t = f._do('GET', p)
        print(f'  {p} -> {st}  {str(t)[:280]}', flush=True)

    st, t = f._do('POST', '/api/hatch/vm/wake', {})
    print(f'  POST /api/hatch/vm/wake -> {st}  {str(t)[:150]}', flush=True)
    ctx.close()
