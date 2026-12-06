"""每 5 分钟一次探针：1 个邮箱测当前出口池是否放行（signal=True/False）。

用途：池被限流期间的恢复监控 + 决定何时重新开跑。
每轮打印一行 JSON：{"ts":..., "round":n, "signal":bool, "result":..., "tos":...}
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

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 24
GAP = int(sys.argv[2]) if len(sys.argv) > 2 else 300
CC = (sys.argv[3] if len(sys.argv) > 3 else 'US').lower()
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pool_probe.jsonl')

for r in range(1, ROUNDS + 1):
    t0 = time.time()
    ts = time.strftime('%Y-%m-%dT%H:%M:%S')
    row = {'round': r, 'ts': ts}
    try:
        with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
            res = attempt_once(mail, CC, 1, 1)
        row.update({'signal': res.get('signal'), 'result': res.get('result'),
                    'tos': res.get('tos_confirm'), 'ip': res.get('ip')})
    except Exception as e:
        row.update({'signal': None, 'result': f'PROBE_ERR {type(e).__name__}'})
    pool = 'RECOVERED' if row.get('signal') else 'STILL_LIMITED'
    print(f'PROBE round={r} ts={ts} signal={row.get("signal")} '
          f'result={row.get("result")} ip={row.get("ip")} -> {pool}', flush=True)
    open(LOG, 'a', encoding='utf-8').write(json.dumps(row, ensure_ascii=False) + '\n')
    if row.get('signal'):
        print('POOL_RECOVERED: 池已恢复，可以重新开跑 S2', flush=True)
        break
    if r < ROUNDS:
        time.sleep(max(5, GAP - (time.time() - t0)))
