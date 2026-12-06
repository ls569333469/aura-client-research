"""S4 结论统计：读 region_s4.jsonl，出「地区 → 条款组 → 能否建号 → 耗时 → 产能」。"""
import json, os, sys, collections

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(x) for x in open(os.path.join(HERE, 'region_s4.jsonl'), encoding='utf-8') if x.strip()]

by_cc = collections.defaultdict(list)
for r in rows:
    by_cc[r.get('cc')].append(r)


def tos_group(v):
    if not v:
        return '-'
    s = v.replace('ntm_create_account:', '').split('_meta_account')[0]
    return s or '-'


print(f'总尝试 {len(rows)} 条，覆盖 {len(by_cc)} 个地区\n')
print(f'{"地区":<5}{"成功":<7}{"尝试":<6}{"单次成功率":<12}{"条款组":<22}{"平均建号耗时":<14}明细')
print('-' * 100)
tot_ok = tot_try = 0
ok_secs = []
usable = []
for cc in sorted(by_cc):
    rs = by_cc[cc]
    ok = sum(1 for r in rs if r.get('result') == 'OK')
    tries = len(rs)
    groups = sorted({tos_group(r.get('tos_confirm')) for r in rs})
    secs = [r.get('sec') for r in rs if r.get('result') == 'OK' and r.get('sec')]
    avg = round(sum(secs) / len(secs), 1) if secs else None
    detail = collections.Counter(r.get('result') for r in rs)
    rate = f'{ok/tries*100:.0f}%'
    print(f'{cc:<5}{ok}/{max(1,len(set(r.get("i") for r in rs)))}    {tries:<6}{rate:<12}'
          f'{"/".join(groups)[:20]:<22}{str(avg)+"s" if avg else "-":<14}{dict(detail)}')
    tot_ok += ok
    tot_try += tries
    if avg:
        ok_secs.append(avg)
    if ok:
        usable.append((cc, ok, rate))

print('-' * 100)
print(f'合计成功 {tot_ok} / 尝试 {tot_try}  单次成功率 {tot_ok/tot_try*100:.0f}%')
if ok_secs:
    a = sum(ok_secs) / len(ok_secs)
    print(f'平均建号耗时 {a:.0f}s → 单线程约 {3600/a:.0f} 个/小时')
print(f'\n可用地区（有成功样本）: {[u[0] for u in usable]}')

print('\n=== 条款组 → 结果统计（判定"结构性不可用"）===')
g = collections.Counter()
for r in rows:
    g[(tos_group(r.get('tos_confirm')), r.get('result'))] += 1
for (grp, res), n in sorted(g.items()):
    print(f'  {grp:<22} {res:<32} {n}')
