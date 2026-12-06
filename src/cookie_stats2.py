"""重新统计：区分 cookie 的『设置』与『删除(Max-Age=0)』，找出 OK 与失败的真实差异。"""
import json, glob, os, sys, collections

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HAR_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'har'))

grp_stat = collections.defaultdict(lambda: collections.Counter())
n = collections.Counter()
detail = collections.defaultdict(list)

for f in sorted(glob.glob(os.path.join(HAR_DIR, '*.har'))):
    name = os.path.basename(f)
    if '_OK_' in name:
        grp = 'OK'
    elif 'tosContentVersionMismatch' in name:
        grp = '409_tos'
    elif 'registrationBlocked' in name:
        grp = '403'
    elif 'accountCreatedWithoutSession' in name:
        grp = '500_nosess'
    else:
        grp = 'other'
    n[grp] += 1
    try:
        ents = json.load(open(f, encoding='utf-8'))['log']['entries']
    except Exception:
        continue
    sets, dels = set(), set()
    for e in ents:
        step = e['request']['url'].rsplit('/', 1)[-1]
        for h in e['response'].get('headers', []):
            if h['name'].lower() != 'set-cookie':
                continue
            raw = h['value']
            cname = raw.split('=')[0].strip()
            is_del = 'Max-Age=0' in raw or 'max-age=0' in raw
            (dels if is_del else sets).add(cname)
    for c in sets:
        grp_stat[grp]['SET_' + c] += 1
    for c in dels:
        grp_stat[grp]['DEL_' + c] += 1
    detail[grp].append((name, sorted(sets), sorted(dels)))

keys = sorted({k for g in grp_stat for k in grp_stat[g]})
print(f'{"项":<34}' + ''.join(f'{g+"(n="+str(n[g])+")":>16}' for g in grp_stat))
print('-' * 100)
for k in keys:
    print(f'{k:<34}' + ''.join(f'{grp_stat[g][k]:>16}' for g in grp_stat))

print('\n=== 每个组的明细（前 2 个样本）===')
for g, lst in detail.items():
    print(f'\n[{g}] 共 {n[g]}')
    for name, s, d in lst[:2]:
        print(f'  {name}')
        print(f'     SET: {s}')
        print(f'     DEL: {d}')
