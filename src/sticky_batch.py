"""A 组：固定 sid（sticky 出口 IP）连续建号，测「单 IP 能建几个」。

Shifter 用户名支持尾部 flag：-sid-<token>-ttl-<seconds>
    固定 IP：customer-<id>-country-us-sid-<SID>-ttl-<TTL>:user@example.com:443
    轮换 IP：不带 sid（每次换新 IP）
"""
import json, os, sys, time
from urllib.parse import urlparse, unquote

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from us_batch import one_round, egress_ip

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
PROXY = envload.get('PROXY') or ''
REGION = envload.get('MUSE_REGION', 'US')
N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
GAP = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
TTL = int(sys.argv[3]) if len(sys.argv) > 3 else 900
SID = sys.argv[4] if len(sys.argv) > 4 else 'stickytest01'


def with_sid(proxy, sid, ttl):
    """把 -sid-xxx-ttl-nnn 插到用户名的末尾 flag 区。"""
    u = urlparse(proxy)
    user = unquote(u.username or '')
    # 去掉已有的 sid/ttl
    parts = user.split('-')
    cut = []
    i = 0
    while i < len(parts):
        if parts[i].lower() in ('sid', 'ttl') and i + 1 < len(parts):
            i += 2
            continue
        cut.append(parts[i])
        i += 1
    base_user = '-'.join(cut)
    new_user = f'{base_user}-sid-{sid}-ttl-{ttl}'
    return f'http://{new_user}:{unquote(u.password or "")}@{u.hostname}:{u.port or 443}'


def main():
    sticky = with_sid(PROXY, SID, TTL)
    print(f'=== A 组：固定 IP（sid={SID}, ttl={TTL}s）N={N} gap={GAP}s ===')
    print(f'proxy = {sticky}')
    rows = []
    with BrowserMail215(API_KEY, MAIL_BASE, proxy=sticky) as mail:
        for i in range(1, N + 1):
            ip = egress_ip_with(sticky)
            t0 = time.time()
            row = one_round(mail, i, proxy=sticky)
            row['ip'] = ip
            row['sec'] = round(time.time() - t0, 1)
            rows.append(row)
            print(f'[round {i}] ip={ip} addr={row.get("addr")} '
                  f'confirm={row.get("confirm")} register={row.get("register")} -> {row.get("result")}')
            if i < N:
                time.sleep(GAP)

    print('\n=== A 组汇总 ===')
    ok = sum(1 for r in rows if r.get('result') == 'OK')
    ips = [r.get('ip') for r in rows]
    print(f'成功 {ok}/{len(rows)}   唯一IP {len(set(ips))}/{len(ips)}')
    for r in rows:
        print(f'  #{r["i"]} ip={r.get("ip")} register={r.get("register","-")} -> {r.get("result")} acct={r.get("acct","-")}')
    open('sticky_result.json', 'w', encoding='utf-8').write(json.dumps(rows, ensure_ascii=False, indent=1))


def egress_ip_with(proxy):
    try:
        from curl_cffi import requests as cr
        r = cr.get('https://api.ipify.org?format=json', impersonate='chrome131',
                   proxies={'http': proxy, 'https': proxy}, timeout=20)
        return json.loads(r.text).get('ip', '?')
    except Exception as e:
        return f'err:{type(e).__name__}'


if __name__ == '__main__':
    main()
