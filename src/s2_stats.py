import json, os, sys, collections

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(x) for x in open(os.path.join(HERE, 'region_v2.jsonl'), encoding='utf-8') if x.strip()]

print(f'总尝试次数: {len(rows)}')
print('\n=== 单次尝试：tos 版本 × 结果（这是"预判"是否有效的判据）===')
c = collections.Counter()
for r in rows:
    v = (r.get('tos_confirm') or '-').replace('ntm_create_account:', '').replace('_meta_account_v3+docs_v2', '')
    c[(v, r.get('result'))] += 1
for (v, res), n in sorted(c.items()):
    print(f'  {v:<12} -> {res:<32} {n}')

print('\n=== 单次尝试的原始成功率（=不重试会怎样）===')
tries = len(rows)
ok_tries = sum(1 for r in rows if r.get('result') == 'OK')
print(f'  {ok_tries}/{tries} = {ok_tries/tries*100:.0f}%  （这是"一次就过"的概率）')

print('\n=== 按首次尝试：只看 try1 ===')
t1 = [r for r in rows if r.get('attempt') == 1]
ok1 = sum(1 for r in t1 if r.get('result') == 'OK')
print(f'  try1 {ok1}/{len(t1)} = {ok1/len(t1)*100:.0f}%  （首次尝试成功率）')

print('\n=== 每个账号用了几次尝试 ===')
att = collections.Counter()
for r in rows:
    if r.get('result') == 'OK':
        att[r.get('attempt')] += 1
for k, v in sorted(att.items()):
    print(f'  第 {k} 次成功: {v} 个账号')

print('\n=== 各国家 × 单次尝试结果 ===')
c2 = collections.Counter()
for r in rows:
    c2[(r.get('cc'), r.get('result'))] += 1
for (cc, res), n in sorted(c2.items()):
    print(f'  {cc:<3} {res:<32} {n}')

print('\n=== 403 / 409 / 5xx / 异常 的分布（判断瓶颈在哪）===')
fc = collections.Counter(r.get('fail_class') for r in rows)
for k, v in fc.items():
    print(f'  {k}: {v}')
