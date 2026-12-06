"""批量登录 6 个日本"已开户"账号，判定是否真已开户（confirm-otp 是否直接给 session / 是否免 checkpoint）。"""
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
OUT = os.path.join(HERE, 'jp_accounts_state.jsonl')

ACCTS = [
    'user@example.com',
    'user@example.com',
    'user@example.com',
    'user@example.com',
    'user@example.com',
    'user@example.com',
]


def msgs(mail, addr):
    st, txt = mail.messages(addr, limit=10)
    try:
        return (json.loads(txt).get('data') or {}).get('messages') or []
    except Exception:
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
            # 日文邮件正文里可能有码
            body = (m.get('body') or m.get('text') or '')
            mm2 = re.search(r'(\d{6})', str(body))
            if mm2:
                return mm2.group(1)
        time.sleep(6)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('jp')) as mail:
    for addr in ACCTS:
        print('=' * 72, flush=True)
        print(f'=== {addr} ===', flush=True)
        ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1366, 'height': 900})
        f = HarFlow(ctx, 'JP')
        rec = {'addr': addr, 'cc': 'JP'}
        try:
            before = newest(msgs(mail, addr))
            f._do('GET', '/api/consent/status')
            f._do('POST', '/api/auth/native/restart')
            st, txt = f._do('POST', '/api/auth/native/send-otp',
                            {'contact_point': addr, 'region': 'JP'}, 'login_home')
            rec['send_otp'] = st
            print(f'  send-otp: {st}  {str(txt)[:110]}', flush=True)
            if st not in (200, 201):
                rec['verdict'] = f'send_{st}'
                OUT and open(OUT, 'a', encoding='utf-8').write(json.dumps(rec, ensure_ascii=False) + '\n')
                ctx.close(); time.sleep(3); continue

            time.sleep(12)
            code = code_after(mail, addr, before)
            rec['code'] = code
            print(f'  取码: {code}', flush=True)
            if not code:
                rec['verdict'] = 'no_code'
                open(OUT, 'a', encoding='utf-8').write(json.dumps(rec, ensure_ascii=False) + '\n')
                ctx.close(); time.sleep(3); continue

            st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                            {'otp_code': code, 'remember_device': True,
                             'supports_muse_link_transparency': True,
                             'security_key_related_origins': True}, 'login_home')
            rec['confirm'] = st
            body = str(txt)
            print(f'  confirm-otp: {st}  {body[:200]}', flush=True)
            if 'auth_meta_session' in body:
                try:
                    sess = json.loads(body).get('auth_meta_session') or {}
                    rec['frl_account_id'] = sess.get('frl_account_id')
                except Exception:
                    pass
                rec['state'] = '已开户（直接给 session）'
            elif 'account_selection_required' in body:
                rec['state'] = '半成品（需选账号）'
            else:
                rec['state'] = f'other {st}'

            ck = [x['name'] for x in ctx.cookies()]
            rec['cookies'] = ck
            st2, txt2 = f._do('GET', '/api/hatch/access')
            rec['hatch_access'] = st2
            rec['hatch_body'] = str(txt2)[:200]
            print(f'  hatch/access: {st2}  {str(txt2)[:150]}', flush=True)
            rec['verdict'] = ('免checkpoint(200)' if st2 == 200 else
                              'checkpoint(403)' if 'checkpointRequired' in str(txt2) else f'{st2}')
            print(f'  ★ {rec["state"]} | {rec["verdict"]}', flush=True)
        except Exception as e:
            rec['verdict'] = f'EXC {type(e).__name__}'
            print('  EXC', e, flush=True)
        open(OUT, 'a', encoding='utf-8').write(json.dumps(rec, ensure_ascii=False) + '\n')
        try:
            ctx.close()
        except Exception:
            pass
        time.sleep(4)
