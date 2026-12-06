"""验证 checkpoint 是不是"限流型"：读 /hatch/checkpoint/status 的 next_check_after_s，
若只是等待窗口，等它过去再请求 /hatch/access 看是否放行。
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'au').lower()
HERE = os.path.dirname(os.path.abspath(__file__))


def msgs(mail, addr):
    st, txt = mail.messages(addr, limit=10)
    try:
        return (json.loads(txt).get('data') or {}).get('messages') or []
    except Exception:
        return []


def newest(ms):
    return max(((m.get('createdAt') or '') for m in ms), default='')


def code_after(mail, addr, after, tries=12):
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
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    f = HarFlow(ctx, CC.upper())

    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, _ = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('send-otp:', st, flush=True)
    time.sleep(12)
    code = code_after(mail, EMAIL, before)
    print('码:', code, flush=True)
    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': code, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('confirm-otp:', st, flush=True)
    st, txt = f._do('POST', '/api/auth/native/select-account',
                    {'account_id': '0', 'remember_device': True,
                     'security_key_related_origins': True}, 'login_home')
    print('select-account:', st, flush=True)
    print('cookies:', [c['name'] for c in ctx.cookies()], flush=True)

    def probe(tag):
        for p in ('/api/hatch/checkpoint/status', '/api/hatch/access',
                  '/api/hatch/activation_statuses'):
            st, txt = f._do('GET', p, None, None) if False else (None, None)
        # 逐个（HarFlow._do 签名: method, path, body, entry）
        for p in ('/api/hatch/checkpoint/status', '/api/hatch/access',
                  '/api/hatch/activation_statuses'):
            try:
                st, txt = f._do('GET', p)
                body = str(txt)
                print(f'  [{tag}] GET {p} -> {st}  {body[:260]}', flush=True)
                if 'next_check_after_s' in body:
                    try:
                        nxt = json.loads(body).get('next_check_after_s')
                        print(f'      next_check_after_s = {nxt}', flush=True)
                    except Exception:
                        pass
            except Exception as e:
                print(f'  [{tag}] {p} -> ERR {type(e).__name__}', flush=True)

    probe('第一次')
    print('\n等待 60 秒后再试（验证是否限流窗口）...', flush=True)
    time.sleep(60)
    probe('60s 后')
    print('\n再等 120 秒...', flush=True)
    time.sleep(120)
    probe('180s 后')
    ctx.close()
