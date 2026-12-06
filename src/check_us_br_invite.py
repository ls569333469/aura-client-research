"""测最早 web 建的 US / BR 账号：是否已开户 + 是否有邀请兑换资格（不自动兑换）。"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
HERE = os.path.dirname(os.path.abspath(__file__))

TARGETS = [
    ('US', 'user@example.com', 'us'),
    ('US', 'user@example.com', 'us'),
    ('US', 'user@example.com', 'us'),
    ('BR', 'user@example.com', 'br'),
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


results = []
with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('us')) as mail:
    for cc, addr, cc_l in TARGETS:
        print('=' * 70, flush=True)
        print(f'=== {cc} {addr} ===', flush=True)
        rec = {'cc': cc, 'addr': addr}
        ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900},
                                       ignore_https_errors=True)
        f = HarFlow(ctx, cc_l.upper())
        try:
            ms = msgs(mail, addr)
            rec['mail_count'] = len(ms)
            rec['latest_mail'] = sorted(ms, key=lambda x: x.get('createdAt') or '',
                                        reverse=True)[0].get('createdAt') if ms else None
            print(f'  历史邮件: {len(ms)}  最新: {rec["latest_mail"]}', flush=True)

            before = newest(ms)
            f._do('GET', '/api/consent/status')
            f._do('POST', '/api/auth/native/restart')
            st, txt = f._do('POST', '/api/auth/native/send-otp',
                            {'contact_point': addr, 'region': cc}, 'login_home')
            rec['send_otp'] = st
            print(f'  send-otp: {st}', flush=True)
            hma = None
            try:
                hma = json.loads(str(txt)).get('has_muse_account')
            except Exception:
                pass
            rec['has_muse_account'] = hma
            print(f'  ★ has_muse_account = {hma}', flush=True)
            if st not in (200, 201):
                rec['verdict'] = f'send_{st}'
                results.append(rec); ctx.close(); time.sleep(3); continue

            time.sleep(12)
            c = code_after(mail, addr, before)
            print(f'  取码: {c}', flush=True)
            if not c:
                rec['verdict'] = 'no_code'
                results.append(rec); ctx.close(); time.sleep(3); continue

            st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                            {'otp_code': c, 'remember_device': True,
                             'supports_muse_link_transparency': True,
                             'security_key_related_origins': True}, 'login_home')
            rec['confirm'] = st
            body = str(txt)
            print(f'  confirm-otp: {st}  {body[:140]}', flush=True)
            rec['session_direct'] = 'auth_meta_session' in body
            rec['need_select'] = 'account_selection_required' in body
            print(f'  直接给session={rec["session_direct"]}  需选账号={rec["need_select"]}', flush=True)

            st2, t2 = f._do('GET', '/api/hatch/access')
            rec['hatch_access'] = st2
            print(f'  /api/hatch/access: {st2}  {str(t2)[:110]}', flush=True)

            st3, t3 = f._do('GET', '/api/hatch/invite')
            rec['hatch_invite'] = st3
            rec['invite_body'] = str(t3)[:200]
            print(f'  /api/hatch/invite: {st3}  {str(t3)[:180]}', flush=True)

            elig = 'ELIGIBLE' in str(t3)
            rec['eligible'] = elig
            if rec['session_direct'] and st2 == 200 and elig:
                rec['verdict'] = '★ 可兑换（已开户+ELIGIBLE）'
            elif hma is True:
                rec['verdict'] = '已开户但无兑换资格'
            elif hma is False:
                rec['verdict'] = '未开户（需 App 激活）'
            else:
                rec['verdict'] = f'未知({st2})'
            print(f'  ★ 判定: {rec["verdict"]}', flush=True)
        except Exception as e:
            rec['verdict'] = f'EXC {type(e).__name__}'
            print('  EXC', type(e).__name__, flush=True)
        results.append(rec)
        try:
            ctx.close()
        except Exception:
            pass
        time.sleep(4)

print('\n' + '=' * 70)
print('汇总:')
for r in results:
    print(f'  {r["cc"]:<4} {str(r["addr"])[:38]:<40} hma={str(r.get("has_muse_account")):<6} '
          f'access={str(r.get("hatch_access")):<5} elig={str(r.get("eligible")):<6} → {r.get("verdict")}')
