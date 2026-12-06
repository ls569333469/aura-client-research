"""S4：地区榜单 —— 每个地区 2 个账号（每号最多 2 次换 IP 重试），并记录耗时算产能。

用法：
    python region_s4.py                  # 默认地区列表，每地区 2 个
    python region_s4.py GB,DE,FR 2 2     # 指定地区 / 每地区数 / 最多重试
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import proxy_for
from region_batch_v2 import attempt_once

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'region_s4.jsonl')

# 官方/常见候选地区（欧洲 + 亚太 + 其它），每地区 2 个账号
DEFAULT = ['GB', 'DE', 'FR', 'IT', 'ES', 'NL', 'PL', 'SE',
           'JP', 'KR', 'IN', 'ID', 'PH', 'TH', 'VN',
           'AU', 'NZ', 'CL', 'CO', 'PE']


def main():
    countries = (sys.argv[1].split(',') if len(sys.argv) > 1 else DEFAULT)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    max_attempts = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    print(f'=== S4 地区榜单：{len(countries)} 地区 × {n} 个，最多 {max_attempts} 次重试 ===', flush=True)

    summary = {}
    with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(countries[0].lower())) as mail:
        for cc in countries:
            cc = cc.strip().upper()
            ok = 0
            times = []
            tries = 0
            detail = {}
            for i in range(1, n + 1):
                for a in range(1, max_attempts + 1):
                    tries += 1
                    row = attempt_once(mail, cc, i, a)
                    open(OUT, 'a', encoding='utf-8').write(json.dumps(row, ensure_ascii=False) + '\n')
                    print(f'  [{cc} #{i} t{a}] ip={row.get("ip")} '
                          f'tos={str(row.get("tos_confirm"))[:46]} '
                          f'register={row.get("register","-")} {row.get("sec")}s -> {row.get("result")}',
                          flush=True)
                    if row.get('result') == 'OK':
                        ok += 1
                        times.append(row.get('sec') or 0)
                        detail['OK'] = detail.get('OK', 0) + 1
                        break
                    detail[row.get('result')] = detail.get(row.get('result'), 0) + 1
                    if a < max_attempts:
                        time.sleep(4)
            summary[cc] = {'ok': ok, 'n': n, 'tries': tries, 'detail': detail,
                           'avg_sec': round(sum(times) / len(times), 1) if times else None}
            print(f'=== {cc}: {ok}/{n}  尝试 {tries} 次  平均建号耗时 {summary[cc]["avg_sec"]}s  {detail} ===', flush=True)
            time.sleep(6)

    print('\n=== S4 地区榜单总表 ===', flush=True)
    print(f'{"地区":<5}{"成功":<8}{"尝试":<6}{"单次成功率":<14}{"平均建号耗时":<12}明细')
    total_ok = 0
    total_tries = 0
    all_ok_secs = []
    for cc, s in summary.items():
        rate = f'{s["ok"]/s["n"]*100:.0f}%'
        print(f'{cc:<5}{s["ok"]}/{s["n"]}    {s["tries"]:<6}{rate:<14}'
              f'{str(s["avg_sec"])+"s":<12}{s["detail"]}')
        total_ok += s['ok']
        total_tries += s['tries']
        if s['avg_sec']:
            all_ok_secs.append(s['avg_sec'])
    print(f'\n合计成功 {total_ok}  总尝试 {total_tries}  单次成功率 {total_ok/total_tries*100:.0f}%')
    if all_ok_secs:
        avg = sum(all_ok_secs) / len(all_ok_secs)
        print(f'平均建号耗时 {avg:.0f}s  →  单线程约 {3600/avg:.0f} 个/小时')
    open(os.path.join(HERE, 'region_s4_summary.json'), 'w', encoding='utf-8').write(
        json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
