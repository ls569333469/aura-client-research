"""用我们早期建的 US/BR 账号打开 /invite/<code>，看是否被当作"已激活"（能兑换）。

对照基准：
  已激活号 -> "兑换成功 / 接受邀请"
  未激活号 -> "Something went wrong"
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
CODE = sys.argv[1] if len(sys.argv) > 1 else '0I2IH2'
HERE = os.path.dirname(os.path.abspath(__file__))

# 早期建的 US / BR 号（来自 region_v2 成功记录）
TARGETS = [
    ('US', 'user@example.com', '1629285543597080', 'us'),
    ('US', 'user@example.com', '1500244983166061', 'us'),
    ('BR', 'user@example.com', '1523909137467012', 'br'),
    ('BR', 'user@example.com', None, 'br'),
]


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


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('us')) as mail:
    for cc, addr, acct, cc_l in TARGETS:
        print('=' * 66)
        print(f'=== {cc} {addr} (acct {acct}) ===', flush=True)
        ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
        page = ctx.new_page()
        f = HarFlow(ctx, cc_l.upper())
        verdict = '?'
        try:
            before = newest(msgs(mail, addr))
            f._do('GET', '/api/consent/status')
            f._do('POST', '/api/auth/native/restart')
            st, _ = f._do('POST', '/api/auth/native/send-otp',
                          {'contact_point': addr, 'region': cc_l.upper()}, 'login_home')
            print('  send-otp:', st, flush=True)
            if st not in (200, 201):
                print('  发码失败，跳过'); ctx.close(); time.sleep(3); continue
            time.sleep(10)
            c = code_after(mail, addr, before)
            print('  码:', c, flush=True)
            st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                            {'otp_code': c, 'remember_device': True,
                             'supports_muse_link_transparency': True,
                             'security_key_related_origins': True}, 'login_home')
            print('  confirm-otp:', st, str(txt)[:160], flush=True)
            # 有 session 才继续
            ck = {x['name'] for x in ctx.cookies()}
            print('  cookies:', sorted(ck), flush=True)

            # 打开兑换页
            page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=60000)
            time.sleep(15)
            body = page.inner_text('body')
            print('  URL:', page.url)
            print('  文本:', (body[:500] or '(空白)').replace('\n', ' | '), flush=True)
            btns = [(b.inner_text() or '').strip() for b in page.query_selector_all('button, a')
                    if (b.inner_text() or '').strip() and len((b.inner_text() or '').strip()) < 40]
            print('  可点:', btns[:8], flush=True)

            low = body.lower()
            if 'something went wrong' in low:
                verdict = '未激活（Something went wrong）'
            elif 'show in library' in low:
                verdict = '有 session 但未激活（Show in library）'
            elif 'redeem' in low or '兑换' in body or 'invite' in low and 'accept' in low:
                verdict = '★ 可能可兑换'
            elif '已兑现' in body or 'redeemed' in low:
                verdict = '已兑现过'
            else:
                verdict = f'其它（{body[:60]}）'
            print(f'  ★ 判定: {verdict}', flush=True)
            page.screenshot(path=os.path.join(HERE, f'ours_invite_{cc}_{addr[:8]}.png'), full_page=True)
        except Exception as e:
            print('  EXC:', type(e).__name__, e, flush=True)
        try:
            ctx.close()
        except Exception:
            pass
        time.sleep(4)
