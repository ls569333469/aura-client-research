"""25 个账号的完整过程审计：逐账号链条 + tos 版本与结果的交叉表 + 耗时。"""
import json, os, sys, collections

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
rows = []
for ln in open(os.path.join(HERE, 'region_batch_har.jsonl'), encoding='utf-8'):
    ln = ln.strip()
    if ln:
        rows.append(json.loads(ln))

print(f'总账号数: {len(rows)}')
print('\n=== 逐账号完整链条 ===')
print(f'{"#":<3}{"国":<4}{"IP":<18}{"tos_restart":<42}{"tos_confirm":<52}{"步骤":<62}{"结果"}')
for i, r in enumerate(rows, 1):
    steps = r.get('steps') or {}
    seq = '/'.join(str(steps.get(k, '-')) for k in ('status', 'restart', 'send-otp', 'confirm-otp', 'register-completion'))
    print(f'{i:<3}{r.get("cc",""):<4}{str(r.get("ip","")):<18}'
          f'{str(r.get("tos_restart","-")):<42}'
          f'{str(r.get("tos_confirm","-")):<52}'
          f'{seq:<62}'
          f'{r.get("result")}')

print('\n=== 交叉表：confirm 返回的 tos 版本 × 结果 ===')
cross = collections.Counter()
for r in rows:
    cross[(r.get('tos_confirm'), r.get('result'))] += 1
for (ver, res), c in sorted(cross.items(), key=lambda x: (str(x[0][1]), str(x[0][0]))):
    print(f'  {str(ver):<52} {str(res):<28} {c}')

print('\n=== 交叉表：国家 × 结果 ===')
c2 = collections.Counter()
for r in rows:
    c2[(r.get('cc'), r.get('result'))] += 1
for (cc, res), c in sorted(c2.items()):
    print(f'  {cc:<4} {res:<28} {c}')

print('\n=== 失败账号明细（含失败位置与响应）===')
for r in rows:
    if r.get('result') != 'OK':
        print(f'  {r.get("cc")} #{r.get("i")} ip={r.get("ip")} addr={r.get("addr")}')
        print(f'     tos: restart={r.get("tos_restart")} confirm={r.get("tos_confirm")}')
        print(f'     steps={r.get("steps")}  result={r.get("result")}')

print('\n=== 成功账号的 acct ===')
for r in rows:
    if r.get('result') == 'OK':
        print(f'  {r.get("cc")} #{r.get("i")} acct={r.get("acct")} ip={r.get("ip")}')

# 汇总
st = collections.Counter(r.get('result') for r in rows)
print('\n=== 结果分布 ===')
for k, v in st.items():
    print(f'  {k}: {v}  ({v/len(rows)*100:.0f}%)')
