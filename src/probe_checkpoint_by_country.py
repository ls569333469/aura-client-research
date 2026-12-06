"""系统测试：我们建的各国家账号，登录后查 /api/hatch/access，看哪些不触发 checkpoint（即不需要人脸）。

从 region_v2 / region_s4 的 OK 账号里，每个国家挑 1 个，逐个登录并探测。
"""
import json, os, re, sys, time
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'checkpoint_by_country.jsonl')

# 收集各国 OK 账号
accts = defaultdict(list)
for f in ('region_v2.jsonl', 'region_s4.jsonl', 'region_batch_har.jsonl'):
    p = os.path.join(HERE, f)
    if not os.path.exists(p):
        continue
    for ln in open(p, encoding='utf-8'):
        ln = ln.strip()
        if not ln:
            continue
        try:
            r = json.loads(ln)
        except Exception:
            continue
        if r.get('result') == 'OK' and r.get('addr'):
            accts[r.get('cc')].append((r['addr'], r.get('acct'), f))

print('各国 OK 账号数:')
for cc in sorted(accts):
    print(f'  {cc}: {len(accts[cc])}')
print()

targets = []
for cc in sorted(accts):
    targets.append((cc, accts[cc][0][0], accts[cc][0][1]))
print(f'将测试 {len(targets)} 个国家各 1 个号\n', flush=True)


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
        time.sleep(5)
    return None


results = []
with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('us')) as mail:
    for cc, addr, acct in targets:
        cc_l = cc.lower()
        print(f'=== {cc} {addr} (acct {acct}) ===', flush=True)
        ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
        f = HarFlow(ctx, cc)
        rec = {'cc': cc, 'addr': addr, 'acct': acct}
        try:
            before = newest(msgs(mail, addr))
            f._do('GET', '/api/consent/status')
            f._do('POST', '/api/auth/native/restart')
            st, _ = f._do('POST', '/api/auth/native/send-otp',
                          {'contact_point': addr, 'region': cc}, 'login_home')
            rec['send_otp'] = st
            if st not in (200, 201):
                rec['verdict'] = f'send_otp_{st}'
                results.append(rec)
                print('  send-otp 失败', flush=True)
                ctx.close(); time.sleep(3); continue
            time.sleep(10)
            code = code_after(mail, addr, before)
            rec['code'] = code
            st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                            {'otp_code': code, 'remember_device': True,
                             'supports_muse_link_transparency': True,
                             'security_key_related_origins': True}, 'login_home')
            rec['confirm'] = st
            if st not in (200, 201):
                rec['verdict'] = f'confirm_{st}'
                results.append(rec)
                print(f'  confirm {st}', flush=True)
                ctx.close(); time.sleep(3); continue
            st, _ = f._do('POST', '/api/auth/native/select-account',
                          {'account_id': '0', 'remember_device': True,
                           'security_key_related_origins': True}, 'login_home')
            rec['select_account'] = st
            ck = {c['name'] for c in ctx.cookies()}
            rec['has_hatch_sess'] = 'hatch_sess' in ck

            st, txt = f._do('GET', '/api/hatch/access')
            rec['hatch_access'] = st
            rec['hatch_body'] = str(txt)[:220]
            if st == 200:
                rec['verdict'] = 'NO_CHECKPOINT ✅'
            elif 'checkpointRequired' in str(txt):
                rec['verdict'] = 'checkpointRequired ❌'
            else:
                rec['verdict'] = f'other {st}'
            print(f'  hatch/access -> {st}  {rec["verdict"]}', flush=True)
        except Exception as e:
            rec['verdict'] = f'EXC {type(e).__name__}'
            print('  EXC', e, flush=True)
        results.append(rec)
        open(OUT, 'a', encoding='utf-8').write(json.dumps(rec, ensure_ascii=False) + '\n')
        try:
            ctx.close()
        except Exception:
            pass
        time.sleep(4)

print('\n=== 汇总（按国家）===')
print(f'{"国家":<5}{"账号":<42}{"hatch/access":<14}判定')
for r in results:
    print(f'{r["cc"]:<5}{str(r["addr"])[:40]:<42}{str(r.get("hatch_access","-")):<14}{r.get("verdict")}')

no_ck = [r for r in results if 'NO_CHECKPOINT' in str(r.get('verdict'))]
print(f'\n不需要 checkpoint 的账号: {len(no_ck)} / {len(results)}')
for r in no_ck:
    print(f'  {r["cc"]} {r["addr"]} acct={r.get("acct")}')
