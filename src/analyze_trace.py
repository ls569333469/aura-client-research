import json

recs = json.load(open('trace_login.json', encoding='utf-8'))
print('== /api/ responses ==')
for r in recs:
    if r['kind'] == 'res' and '/api/' in r['url']:
        print(f"{r['status']:3d}  {r['url'].split('?')[0]}")

print()
print('== key requests (headers) ==')
seen = {}
for r in recs:
    if r['kind'] == 'req' and '/api/' in r['url']:
        seen[r['url'].split('?')[0]] = r
for u, r in seen.items():
    print(u, '|', r['method'], '|', json.dumps(r['headers'], ensure_ascii=False))
    if r['post']:
        print('   body:', r['post'][:300])
