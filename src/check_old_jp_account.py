"""检查老账号 user@example.com（日本，应已开户）是否能进设置页找到「兑换邀请码」入口。

流程：登录 -> 查 hatch/access -> 打开 /settings 等路径 -> 找 兑换/Redeem 入口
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'jp').lower()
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
                return mm.group(1), m.get('subject')
        time.sleep(6)
    return None, None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    f = HarFlow(ctx, CC.upper())

    print(f'=== 账号 {EMAIL}（{CC.upper()}）===', flush=True)
    before = newest(msgs(mail, EMAIL))
    print('  已有邮件数:', len(msgs(mail, EMAIL)), ' 最新:', before, flush=True)

    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, _ = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('  send-otp:', st, flush=True)
    time.sleep(12)
    c, subj = code_after(mail, EMAIL, before)
    print('  码:', c, '|', subj, flush=True)

    st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                    {'otp_code': c, 'remember_device': True,
                     'supports_muse_link_transparency': True,
                     'security_key_related_origins': True}, 'login_home')
    print('  confirm-otp:', st, str(txt)[:250], flush=True)

    # 是否需要选账号
    st2, txt2 = f._do('POST', '/api/auth/native/select-account',
                      {'account_id': '0', 'remember_device': True,
                       'security_key_related_origins': True}, 'login_home')
    print('  select-account:', st2, str(txt2)[:200], flush=True)

    print('  cookies:', [x['name'] for x in ctx.cookies()], flush=True)

    st, txt = f._do('GET', '/api/hatch/access')
    print('  hatch/access:', st, str(txt)[:250], flush=True)

    # 试设置页各路径
    for path in ('/settings', '/settings/general', '/settings/usage', '/usage',
                 '/chat/settings', '/', '/chat'):
        print(f'\n=== 打开 {path} ===', flush=True)
        try:
            page.goto('https://muse.ai' + path, wait_until='domcontentloaded', timeout=60000)
            time.sleep(12)
            print('  URL:', page.url)
            body = page.inner_text('body')
            print('  文本:', (body[:350] or '(空白)').replace('\n', ' | '), flush=True)
            kw = [w for w in ('兑换', 'Redeem', 'redeem', 'usage', 'Usage', '邀请', 'invite')
                  if w in body or w in page.content()]
            if kw:
                print('  ★ 命中关键词:', kw, flush=True)
            for b in page.query_selector_all('button, a'):
                t = (b.inner_text() or '').strip()
                if t and len(t) < 40:
                    print('  元素:', t[:38])
        except Exception as e:
            print('  err', e)
    page.screenshot(path=os.path.join(HERE, 'jp_old_settings.png'), full_page=True)
    ctx.close()
