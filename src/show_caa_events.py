import json, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
recs = json.load(open('trace_login.json', encoding='utf-8'))
print('=== /api/auth/caa-events 请求体 ===')
n = 0
for r in recs:
    if r['kind'] == 'req' and 'caa-events' in r['url']:
        n += 1
        print(f'--- #{n}  headers={json.dumps(r.get("headers", {}), ensure_ascii=False)}')
        print('    body:', (r.get('post') or '')[:1200])
        print()
print('total caa-events requests:', n)
print()
print('=== /api/falco 请求体（前 600）===')
for r in recs:
    if r['kind'] == 'req' and '/api/falco' in r['url']:
        print('    ', (r.get('post') or '')[:600])
        break
