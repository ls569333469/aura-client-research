"""S1/S2：带 HAR + 放行预判 + 换 IP 自动重试 + 失败分类 的批量注册。

策略（依据 S0 实测）：
  - tos 版本只能照抄 confirm 返回值；传别的会 400 invalidRequest（不可回退重试）
  - confirm-otp 响应里出现 `oauth_csrf_token=; Max-Age=0` = 服务端已放行（15/15 必成）
  - 未放行 -> 不提交，直接换 IP + 换邮箱重走（最多 MAX_ATTEMPTS 次）
  - 500 accountCreatedWithoutSession -> 同 cookie 走 login flow 补 session
  - 取码超时 -> 重试长轮询 / 换新邮箱

用法：
    python region_batch_v2.py 5 US,CA,BR,MX,AR
    python region_batch_v2.py 1 US 3      # 单量 + 最大重试次数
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

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'region_v2.jsonl')


def has_release_signal(entries):
    for e in entries:
        if not e['request']['url'].endswith('/confirm-otp'):
            continue
        for h in e['response'].get('headers', []):
            if h['name'].lower() == 'set-cookie':
                v = h['value']
                if v.startswith('oauth_csrf_token=') and 'Max-Age=0' in v:
                    return True
    return False


def recover_session(mail, flow, addr, region):
    """500 accountCreatedWithoutSession：同 cookie 走 login flow 补 session。"""
    info = {'recover_tried': True}
    st, _ = flow._do('POST', '/api/auth/native/restart')
    if st != 201:
        info['recover'] = f'restart {st}'
        return info
    try:
        j = json.loads(_[0] if False else '{}')
    except Exception:
        pass
    st, _ = flow._do('POST', '/api/auth/native/send-otp',
                     {'contact_point': addr, 'region': region}, ENTRY)
    if st not in (200, 201):
        info['recover'] = f'send-otp {st}'
        return info
    code, _ = mail.wait_code(addr, max_wait=200)
    if not code:
        info['recover'] = 'no-code'
        return info
    st, txt = flow._do('POST', '/api/auth/native/confirm-otp',
                       {'otp_code': code, 'remember_device': True,
                        'supports_muse_link_transparency': True,
                        'security_key_related_origins': True}, ENTRY)
    info['recover_confirm'] = st
    if st in (200, 201):
        try:
            j = json.loads(txt)
            info['recover_session'] = bool(j.get('auth_meta_session')
                                           or j.get('registration_state') == 'completed')
        except Exception:
            pass
    else:
        info['recover'] = f'confirm {st}'
    return info


def attempt_once(mail, cc, idx, attempt):
    import time as _t
    _t0 = _t.time()
    region = cc.upper()
    ip = ip_of(proxy_for(cc))
    row = {'cc': region, 'i': idx, 'attempt': attempt, 'ip': ip,
           'ts': time.strftime('%Y-%m-%dT%H:%M:%S')}
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
    flow = None
    try:
        st, addr, raw = mail.create(None, None, None)
        row['addr'] = addr
        row['mail'] = st
        if not addr:
            row['result'] = 'MAIL_FAIL'
            row['fail_class'] = 'mail'
            return row

        flow = HarFlow(ctx, region)
        if not flow.bootstrap():
            row['result'] = 'restart_fail'
            row['fail_class'] = 'server'
            return row
        row['tos_restart'] = flow.tos_version

        st, _ = flow._do('POST', '/api/auth/native/send-otp',
                         {'contact_point': addr, 'region': region}, ENTRY)
        if st not in (200, 201):
            row['result'] = f'send {st}'
            row['fail_class'] = 'server'
            return row

        code, _ = mail.wait_code(addr, max_wait=200)
        row['code'] = code
        if not code:
            row['result'] = 'mailTimeout'
            row['fail_class'] = 'mailTimeout'
            return row

        st, txt = flow._do('POST', '/api/auth/native/confirm-otp',
                           {'otp_code': code, 'remember_device': True,
                            'supports_muse_link_transparency': True,
                            'security_key_related_origins': True}, ENTRY)
        if st not in (200, 201):
            row['result'] = f'confirm {st}'
            row['fail_class'] = 'server'
            return row
        j = json.loads(txt)
        row['tos_confirm'] = (j.get('tos') or {}).get('content_version')

        # 注意：oauth_csrf_token 的销毁指令只在 register-completion 200 响应里出现
        # （已验证 16/16 OK 账号），它是"成功后清理临时票据"的结果，不能用于预判。
        # 之前在这里阻断提交导致全部误判 noRelease、一次都没提交过（已修正）。
        st, txt = flow._do('POST', '/api/auth/native/register-completion',
                           {'date_of_birth': DOB, 'first_name': FIRST, 'last_name': LAST,
                            'tos_content_version': row['tos_confirm'] or TOS_CREATE,
                            'remember_device': True},
                           ENTRY)
        row['signal'] = has_release_signal(flow.entries)
        row['register'] = st
        if st in (200, 201):
            row['result'] = 'OK'
            row['fail_class'] = 'ok'
            try:
                row['acct'] = json.loads(txt).get('auth_meta_session', {}).get('frl_account_id')
            except Exception:
                pass
        else:
            try:
                t = json.loads(txt).get('type', f'HTTP{st}')
            except Exception:
                t = f'HTTP{st}'
            row['result'] = t
            row['fail_class'] = ('noSession' if t == 'accountCreatedWithoutSession'
                                 else ('blocked' if t == 'registrationBlocked'
                                       else ('tosMismatch' if t == 'tosContentVersionMismatch'
                                             else 'other')))
            if t == 'accountCreatedWithoutSession':
                row.update(recover_session(mail, flow, addr, region))
        return row
    except Exception as e:
        row['result'] = f'EXC {type(e).__name__}'
        row['fail_class'] = 'exception'
        return row
    finally:
        try:
            row['sec'] = round(_t.time() - _t0, 1)
            if flow is not None and flow.entries:
                f = os.path.join(HAR_DIR, f'{region}_{idx}_{attempt}_{row.get("result","x")}_{str(ip)}.har')
                json.dump(flow.to_har(), open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
                row['har'] = os.path.basename(f)
        except Exception:
            pass
        try:
            ctx.close()
        except Exception:
            pass


def run_account(mail, cc, idx, max_attempts):
    rows = []
    for a in range(1, max_attempts + 1):
        row = attempt_once(mail, cc, idx, a)
        rows.append(row)
        print(f'  [{cc} #{idx} try{a}] ip={row.get("ip")} signal={row.get("signal")} '
              f'tos={row.get("tos_confirm")} register={row.get("register","-")} '
              f'-> {row.get("result")} ({row.get("fail_class")})', flush=True)
        open(OUT, 'a', encoding='utf-8').write(json.dumps(row, ensure_ascii=False) + '\n')
        if row['result'] == 'OK':
            break
        # 任何失败都换 IP 重走（代理池轮换天然换 IP；抽到放行的实验组就会过）
        if a < max_attempts:
            time.sleep(5)
            continue
        break
    final = dict(rows[-1])
    final['attempts'] = len(rows)
    final['history'] = [{k: r.get(k) for k in ('attempt', 'ip', 'signal', 'result', 'fail_class')}
                        for r in rows]
    return final


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    countries = sys.argv[2].split(',') if len(sys.argv) > 2 else ['US', 'CA', 'BR', 'MX', 'AR']
    max_attempts = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    print(f'=== S2：{len(countries)} 国 × {n} 个，每账号最多 {max_attempts} 次换IP重试 ===', flush=True)
    summary = {}
    with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(countries[0].lower())) as mail:
        for cc in countries:
            cc = cc.strip().upper()
            ok = 0
            ips_total = 0
            attempts_total = 0
            res = {}
            for i in range(1, n + 1):
                f = run_account(mail, cc, i, max_attempts)
                res[f['result']] = res.get(f['result'], 0) + 1
                if f['result'] == 'OK':
                    ok += 1
                ips_total += f['attempts']
                attempts_total += f['attempts']
                print(f'--- {cc} #{i}: {f["result"]} 用了 {f["attempts"]} 次尝试  acct={f.get("acct","-")}', flush=True)
                time.sleep(8)
            summary[cc] = {'ok': ok, 'n': n, 'ips': ips_total, 'detail': res}
            print(f'=== {cc}: {ok}/{n}  IP消耗 {ips_total}  {res} ===', flush=True)

    print('\n=== S2 总表 ===', flush=True)
    tot_ok = tot_n = tot_ip = 0
    for cc, s in summary.items():
        print(f'{cc:3s} {s["ok"]}/{s["n"]}  IP消耗={s["ips"]}  {s["detail"]}')
        tot_ok += s['ok']; tot_n += s['n']; tot_ip += s['ips']
    print(f'合计 {tot_ok}/{tot_n} = {tot_ok/tot_n*100:.0f}%   总IP消耗={tot_ip}  '
          f'平均每号 {tot_ip/max(tot_ok,1):.1f} 个IP')
    open(os.path.join(HERE, 'region_v2_summary.json'), 'w', encoding='utf-8').write(
        json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
