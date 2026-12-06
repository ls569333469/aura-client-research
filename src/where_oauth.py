import json, glob, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HAR_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'har'))

print('=== oauth_csrf_token 销毁指令出现在哪个响应里 ===')
for f in sorted(glob.glob(os.path.join(HAR_DIR, '*.har'))):
    name = os.path.basename(f)
    try:
        ents = json.load(open(f, encoding='utf-8'))['log']['entries']
    except Exception:
        continue
    hits = []
    for e in ents:
        step = e['request']['url'].rsplit('/', 1)[-1]
        for h in e['response'].get('headers', []):
            if h['name'].lower() == 'set-cookie' and 'oauth_csrf_token=' in h['value']:
                hits.append((step, e['response']['status']))
    if hits:
        grp = 'OK' if '_OK_' in name else 'FAIL'
        print(f'  [{grp}] {name[:46]:<46} -> {hits}')
