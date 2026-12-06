"""S0：验证 409 之后同一个 flow 能否用另一个 tos 版本重提交。

流程（每个账号）：
  restart -> send-otp -> 取码 -> confirm-otp（记录放行信号）
  第 1 次 register-completion：故意用 tx_il_v2（已知坏版本）
  若 409 -> 第 2 次 register-completion：改用 default_v1（看同 flow 是否还有效）
记录：signal / r1_status / r1_type / r2_status / r2_type / 最终结果 + HAR
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for, ip_of, HAR_DIR, TOS_CREATE

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
DOB = envload.get('MUSE_DOB', '1990-06-15')
FIRST = envload.get('MUSE_FIRST', 'Yuki')
LAST = envload.get('MUSE_LAST', 'Tanaka')
ENTRY = envload.get('MUSE_ENTRY', 'login_home')
TOS_TX = 'ntm_create_account:tx_il_v2_meta_account_v3+docs_v2'

N = int(sys.argv[1]) if len(sys.argv) > 1 else 2
CC = (sys.argv[2] if len(sys.argv) > 2 else 'US').lower()


def has_release_signal(entries):
    """confirm-otp 响应里是否出现 oauth_csrf_token 销毁指令 = 服务端放行。"""
    for e in entries:
        if not e['request']['url'].endswith('/confirm-otp'):
            continue
        for h in e['response'].get('headers', []):
            if h['name'].lower() == 'set-cookie':
                v = h['value']
                if v.startswith('oauth_csrf_token=') and 'Max-Age=0' in v:
                    return True
    return False


def probe(mail, idx):
    region = CC.upper()
    ip = ip_of(proxy_for(CC))
    row = {'i': idx, 'cc': region, 'ip': ip, 'ts': time.strftime('%Y-%m-%dT%H:%M:%S')}
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
    flow = None
    try:
        st, addr, raw = mail.create(None, None, None)
        row['addr'] = addr
        if not addr:
            row['result'] = f'MAIL_FAIL {st}'
            return row
        flow = HarFlow(ctx, region)
        if not flow.bootstrap():
            row['result'] = 'restart_fail'
            return row
        row['tos_restart'] = flow.tos_version

        st, _ = flow._do('POST', '/api/auth/native/send-otp',
                         {'contact_point': addr, 'region': region}, ENTRY)
        if st not in (200, 201):
            row['result'] = f'send {st}'; return row
        code, _ = mail.wait_code(addr, max_wait=200)
        row['code'] = code
        if not code:
            row['result'] = 'no-code'; return row

        st, txt = flow._do('POST', '/api/auth/native/confirm-otp',
                           {'otp_code': code, 'remember_device': True,
                            'supports_muse_link_transparency': True,
                            'security_key_related_origins': True}, ENTRY)
        if st not in (200, 201):
            row['result'] = f'confirm {st}'; return row
        j = json.loads(txt)
        row['tos_confirm'] = (j.get('tos') or {}).get('content_version')
        row['signal'] = has_release_signal(flow.entries)

        # 第 1 次：故意用坏版本（若 confirm 本身就是 tx_il_v2，则用 default_v1 作为"第二个"）
        first_tos = TOS_TX if row['tos_confirm'] != TOS_TX else TOS_CREATE
        st1, t1 = flow._do('POST', '/api/auth/native/register-completion',
                           {'date_of_birth': DOB, 'first_name': FIRST, 'last_name': LAST,
                            'tos_content_version': first_tos, 'remember_device': True}, ENTRY)
        row['r1_status'] = st1
        row['r1_tos'] = first_tos
        try:
            row['r1_type'] = json.loads(t1).get('type') or 'OK'
        except Exception:
            row['r1_type'] = '?'
        if st1 in (200, 201):
            row['result'] = 'OK_first_try'
            return row

        # 第 2 次：同 flow 换另一个版本
        second_tos = TOS_CREATE if first_tos == TOS_TX else TOS_TX
        time.sleep(1)
        st2, t2 = flow._do('POST', '/api/auth/native/register-completion',
                           {'date_of_birth': DOB, 'first_name': FIRST, 'last_name': LAST,
                            'tos_content_version': second_tos, 'remember_device': True}, ENTRY)
        row['r2_status'] = st2
        row['r2_tos'] = second_tos
        try:
            row['r2_type'] = json.loads(t2).get('type') or 'OK'
        except Exception:
            row['r2_type'] = '?'
        row['result'] = ('OK_after_retry' if st2 in (200, 201)
                         else f'refused_again({row["r2_type"]})')
        return row
    except Exception as e:
        row['result'] = f'EXC {type(e).__name__}: {str(e)[:50]}'
        return row
    finally:
        try:
            if flow is not None and flow.entries:
                f = os.path.join(HAR_DIR, f'S0_{region}_{idx}_{row.get("result","x")}_{ip}.har')
                json.dump(flow.to_har(), open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
                row['har'] = os.path.basename(f)
        except Exception:
            pass
        try:
            ctx.close()
        except Exception:
            pass


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    print(f'=== S0：{N} 个账号（{CC.upper()}）===', flush=True)
    out = []
    for i in range(1, N + 1):
        r = probe(mail, i)
        out.append(r)
        print(f'[{i}] ip={r.get("ip")} signal={r.get("signal")} '
              f'confirm={r.get("tos_confirm")} '
              f'r1={r.get("r1_status")}/{r.get("r1_type")} '
              f'r2={r.get("r2_status")}/{r.get("r2_type")} -> {r.get("result")}', flush=True)
        print(f'     har={r.get("har")}', flush=True)
        open('s0_probe_409.jsonl', 'a', encoding='utf-8').write(json.dumps(r, ensure_ascii=False) + '\n')
        time.sleep(8)
print('\n=== S0 结论判据 ===')
print('若出现 OK_after_retry → 409 后同 flow 可用，改动1走"同flow换版本重试"')
print('若全部 refused_again  → 409 后 flow 已废，只能换 IP 重走')
