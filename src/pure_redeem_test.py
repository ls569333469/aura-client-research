"""纯协议兑换验证：不发 UI，只用 cookie POST /api/hatch/invite-code/redeem。

这是"③ 兑换"环节能否完全协议化的判定实验。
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
CODE = sys.argv[2] if len(sys.argv) > 2 else '0I2IH2'
CC = (sys.argv[3] if len(sys.argv) > 3 else 'jp').lower()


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
    ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1366, 'height': 900},
                                   ignore_https_errors=True)
    f = HarFlow(ctx, CC.upper())
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    time.sleep(12)
    c = code_after(mail, EMAIL, before)
    print('登录码:', c, flush=True)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': c, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, flush=True)

    # 兑换前先读资格
    st, txt = f._do('GET', '/api/hatch/invite')
    print('\n兑换前 invite_state:', str(txt)[:200], flush=True)

    # ★ 纯协议兑换
    print(f'\n=== POST /api/hatch/invite-code/redeem  {{"code":"{CODE}","supportsRedemptionStatus":true}} ===', flush=True)
    st, txt = f._do('POST', '/api/hatch/invite-code/redeem',
                    {'code': CODE, 'supportsRedemptionStatus': True}, 'login_home')
    print('  status:', st, flush=True)
    print('  body  :', str(txt)[:400], flush=True)

    # 兑换后再读
    st2, txt2 = f._do('GET', '/api/hatch/invite')
    print('\n兑换后 invite_state:', str(txt2)[:200], flush=True)
    ctx.close()
