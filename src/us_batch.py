"""US 出口批量测试：同一代理入口连续建号 N 次，记录每次出口 IP 与最终状态。

目的：判断「美国出口是只能建 1 个，还是可以批量」。
输出：每轮 出口IP / 邮箱 / 各步状态 / register-completion 结果 + 汇总。
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from run_full import MuseFlow, encode_password

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
PROXY = envload.get('PROXY') or None
REGION = envload.get('MUSE_REGION', 'US')
DOB = envload.get('MUSE_DOB', '1990-06-15')
FIRST = envload.get('MUSE_FIRST', 'Yuki')
LAST = envload.get('MUSE_LAST', 'Tanaka')
ENTRY = envload.get('MUSE_ENTRY', 'login_home')
N = int(sys.argv[1]) if len(sys.argv) > 1 else 6
GAP = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0

try:
    from curl_cffi import requests as cr
except Exception:
    cr = None


def egress_ip():
    if not cr:
        return '?'
    try:
        r = cr.get('https://api.ipify.org?format=json', impersonate='chrome131',
                   proxies={'http': PROXY, 'https': PROXY} if PROXY else None, timeout=20)
        return json.loads(r.text).get('ip', '?')
    except Exception as e:
        return f'err:{type(e).__name__}'


def one_round(mail, idx, proxy=None):
    addr = None
    row = {'i': idx}
    try:
        st, addr, raw = mail.create(None, None, None)
        row['mail_status'] = st
        row['addr'] = addr
        if not addr:
            row['result'] = f'MAIL_FAIL {st}'
            return row

        f = MuseFlow(REGION, proxy=(proxy or PROXY), delay=0, verbose=False)
        f.req('/api/consent/status', method='GET')
        st, txt = f.req('/api/auth/native/restart')
        row['restart'] = st
        if st != 201:
            row['result'] = f'RESTART_FAIL {st}'
            return row
        f.csrf = json.loads(txt)['csrf_token']
        f.tos_version = json.loads(txt)['tos']['content_version']

        st, txt = f.req('/api/auth/native/send-otp',
                        {'contact_point': addr, 'region': REGION}, ENTRY)
        row['send_otp'] = st
        if st not in (200, 201):
            row['result'] = f'SEND_FAIL {st}'
            return row

        code, _ = mail.wait_code(addr, max_wait=200)
        row['code'] = code
        if not code:
            row['result'] = 'NO_CODE'
            return row

        st, txt = f.req('/api/auth/native/confirm-otp',
                        {'otp_code': code, 'remember_device': True,
                         'supports_muse_link_transparency': True,
                         'security_key_related_origins': True}, ENTRY)
        row['confirm'] = st
        if st not in (200, 201):
            row['result'] = f'CONFIRM_FAIL {st}'
            return row
        j = json.loads(txt)
        if isinstance(j.get('tos'), dict) and j['tos'].get('content_version'):
            f.tos_version = j['tos']['content_version']

        st, txt = f.req('/api/auth/native/register-completion',
                        {'date_of_birth': DOB, 'first_name': FIRST, 'last_name': LAST,
                         'tos_content_version': f.tos_version, 'remember_device': True},
                        ENTRY)
        row['register'] = st
        if st in (200, 201):
            row['result'] = 'OK'
            try:
                row['acct'] = json.loads(txt).get('auth_meta_session', {}).get('frl_account_id')
            except Exception:
                pass
        else:
            try:
                row['result'] = json.loads(txt).get('type', f'HTTP{st}')
            except Exception:
                row['result'] = f'HTTP{st}'
            row['detail'] = txt[:160]
        return row
    except Exception as e:
        row['result'] = f'EXC {type(e).__name__}: {e}'
        return row


def main():
    print(f'=== US 批量测试: N={N}, gap={GAP}s, region={REGION}, entry={ENTRY} ===')
    print(f'proxy = {PROXY}')
    rows = []
    with BrowserMail215(API_KEY, MAIL_BASE, proxy=PROXY) as mail:
        for i in range(1, N + 1):
            ip = egress_ip()
            t0 = time.time()
            row = one_round(mail, i)
            row['ip'] = ip
            row['sec'] = round(time.time() - t0, 1)
            rows.append(row)
            print(f'[round {i}] ip={ip} addr={row.get("addr")} '
                  f'code={row.get("code")} register={row.get("register")} '
                  f'-> {row.get("result")}  ({row["sec"]}s)')
            if row.get('detail'):
                print('        detail:', row['detail'])
            if i < N:
                time.sleep(GAP)

    print('\n=== 汇总 ===')
    ok = sum(1 for r in rows if r.get('result') == 'OK')
    print(f'成功 {ok}/{len(rows)}')
    for r in rows:
        print(f'  #{r["i"]:>2} ip={r.get("ip","?"):<16} {r.get("result","?"):<28} '
              f'register={r.get("register","-")} acct={r.get("acct","-")}')
    open('us_batch_result.json', 'w', encoding='utf-8').write(
        json.dumps(rows, ensure_ascii=False, indent=1))
    print('\n明细已存 us_batch_result.json')


if __name__ == '__main__':
    main()
