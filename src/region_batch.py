"""多国家 × 每国 N 个账号的批量测试（web 通道 /api/auth/native/*）。

每个账号用**轮换出口 IP**（不固定 sid），因此每国 N 个 = N 个不同 IP。
结果逐轮追加写入 region_batch.jsonl，便于中断续跑。

用法：
    python region_batch.py 5 US,CA,BR,MX,AR,CL,CO,FR,IT,ES
    python region_batch.py 5 US            # 单国
"""
import json, os, sys, time
from urllib.parse import urlparse, unquote

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from run_full import MuseFlow

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
PROXY = envload.get('PROXY') or ''
DOB = envload.get('MUSE_DOB', '1990-06-15')
FIRST = envload.get('MUSE_FIRST', 'Yuki')
LAST = envload.get('MUSE_LAST', 'Tanaka')
ENTRY = envload.get('MUSE_ENTRY', 'login_home')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'region_batch.jsonl')


def proxy_for(cc):
    """把 country-xx 换成本轮国家，不带 sid（轮换 IP）。"""
    u = urlparse(PROXY)
    user = unquote(u.username or '')
    parts = user.split('-')
    cut, i = [], 0
    while i < len(parts):
        if parts[i].lower() in ('country', 'sid', 'ttl') and i + 1 < len(parts):
            i += 2
            continue
        cut.append(parts[i]); i += 1
    return f'http://{"-".join(cut)}-country-{cc}:{unquote(u.password or "")}@{u.hostname}:{u.port or 443}'


def ip_of(proxy):
    try:
        from curl_cffi import requests as cr
        r = cr.get('https://api.ipify.org?format=json', impersonate='chrome131',
                   proxies={'http': proxy, 'https': proxy}, timeout=20)
        return json.loads(r.text).get('ip', '?')
    except Exception as e:
        return f'err:{type(e).__name__}'


def one(mail, cc, idx):
    proxy = proxy_for(cc)
    region = cc.upper()
    ip = ip_of(proxy)
    row = {'cc': region, 'i': idx, 'ip': ip, 'ts': time.strftime('%Y-%m-%dT%H:%M:%S')}
    try:
        st, addr, raw = mail.create(None, None, None)
        row['mail'] = st
        row['addr'] = addr
        if not addr:
            if 'cf' in (raw or '').lower() or st == 403:
                mail._warmup()
                st, addr, raw = mail.create(None, None, None)
                row['mail'] = f'{st}(retry)'
                row['addr'] = addr
            if not addr:
                row['result'] = f'MAIL_FAIL {st}'
                return row

        f = MuseFlow(region, proxy=proxy, delay=0, verbose=False)
        f.req('/api/consent/status', method='GET')
        st, txt = f.req('/api/auth/native/restart')
        row['restart'] = st
        if st != 201:
            row['result'] = f'restart {st}'
            return row
        f.csrf = json.loads(txt)['csrf_token']
        f.tos_version = json.loads(txt)['tos']['content_version']

        st, _ = f.req('/api/auth/native/send-otp',
                      {'contact_point': addr, 'region': region}, ENTRY)
        row['send'] = st
        if st not in (200, 201):
            row['result'] = f'send {st}'
            return row

        code, _ = mail.wait_code(addr, max_wait=200)
        row['code'] = code
        if not code:
            row['result'] = 'no-code'
            return row

        st, txt = f.req('/api/auth/native/confirm-otp',
                        {'otp_code': code, 'remember_device': True,
                         'supports_muse_link_transparency': True,
                         'security_key_related_origins': True}, ENTRY)
        row['confirm'] = st
        if st not in (200, 201):
            row['result'] = f'confirm {st}'
            return row
        j = json.loads(txt)
        if isinstance(j.get('tos'), dict) and j['tos'].get('content_version'):
            f.tos_version = j['tos']['content_version']

        st, txt = f.req('/api/auth/native/register-completion',
                        {'date_of_birth': DOB, 'first_name': FIRST, 'last_name': LAST,
                         'tos_content_version': f.tos_version, 'remember_device': True}, ENTRY)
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
        return row
    except Exception as e:
        row['result'] = f'EXC {type(e).__name__}: {str(e)[:60]}'
        return row


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    countries = sys.argv[2].split(',') if len(sys.argv) > 2 else ['US', 'CA', 'BR']
    print(f'=== {len(countries)} 国 × {n} 个  ===', flush=True)
    print('countries:', ','.join(countries), flush=True)
    summary = {}
    with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(countries[0].lower())) as mail:
        for cc in countries:
            cc = cc.strip().upper()
            ok = 0
            res = {}
            for i in range(1, n + 1):
                row = one(mail, cc, i)
                res[row.get('result')] = res.get(row.get('result'), 0) + 1
                if row.get('result') == 'OK':
                    ok += 1
                print(f'[{cc} {i}/{n}] ip={row.get("ip")} addr={row.get("addr")} '
                      f'confirm={row.get("confirm","-")} register={row.get("register","-")} '
                      f'-> {row.get("result")}', flush=True)
                open(OUT, 'a', encoding='utf-8').write(json.dumps(row, ensure_ascii=False) + '\n')
                time.sleep(10)
            summary[cc] = {'ok': ok, 'n': n, 'detail': res}
            print(f'--- {cc}: {ok}/{n}   {res}', flush=True)

    print('\n=== 总表 ===', flush=True)
    print(f'{"国家":<5}{"成功":<7}{"明细"}')
    for cc, s in summary.items():
        print(f'{cc:<5}{s["ok"]}/{s["n"]}   {s["detail"]}')
    open('region_batch_summary.json', 'w', encoding='utf-8').write(
        json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
