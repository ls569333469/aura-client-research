import re

h = open(r'web/215docs.html', encoding='utf-8', errors='ignore').read()
print('len =', len(h))

paths = sorted(set(re.findall(r'"(?:https?://[a-z0-9.:\-]+)?(/api/[A-Za-z0-9_.\-/{}\[\]?=&%:]+)"', h)))
print('\n== api paths ==')
for p in paths[:100]:
    print(' ', p)

print('\n== auth headers ==')
for kw in ['X-API-Key', 'api-key', 'api_key', 'Authorization', 'Bearer', 'token']:
    hits = list(re.finditer(kw, h))
    if not hits:
        continue
    print(f'### {kw}  hits={len(hits)}')
    for m in hits[:2]:
        print('  ', h[max(0, m.start() - 220):m.start() + 300].replace('\n', ' ')[:520])

print('\n== 关键中文段（创建邮箱/收件/接码）==')
for kw in ['创建邮箱', '收件', '轮询', '验证码', '邮箱地址', '临时邮箱']:
    hits = list(re.finditer(kw, h))
    print(f'### {kw} hits={len(hits)}')
    for m in hits[:2]:
        seg = re.sub(r'<[^>]+>', ' ', h[max(0, m.start() - 400):m.start() + 400])
        seg = re.sub(r'\s+', ' ', seg)
        print('  ', seg[:450])
