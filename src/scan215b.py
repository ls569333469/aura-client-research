import re, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
h = open(r'web/215docs.html', encoding='utf-8', errors='ignore').read()

print('== endpoints (maliapi.215.im) ==')
eps = sorted(set(re.findall(r'https://maliapi\.215\.im(/v1/[A-Za-z0-9_./{}\-]+)', h)))
for e in eps:
    print(' ', e)

print('\n== endpoints (bare /v1/...) ==')
eps2 = sorted(set(re.findall(r'<code[^>]*>(\/v1\/[A-Za-z0-9_./{}\-]+)<', h)))
for e in eps2:
    print(' ', e)

print('\n== curl examples ==')
for m in re.finditer(r'code-url', h):
    seg = re.sub(r'<[^>]+>', '', h[max(0, m.start() - 60):m.start() + 700])
    seg = re.sub(r'\s+', ' ', seg)
    if '/v1/' in seg:
        print('---', seg[:600])

print('\n== 关键段落 ==')
for kw in ['创建', '轮询', '验证', '邮件列表', 'messages', 'inbox']:
    for m in list(re.finditer(kw, h))[:2]:
        seg = re.sub(r'<[^>]+>', ' ', h[max(0, m.start() - 300):m.start() + 500])
        seg = re.sub(r'\s+', ' ', seg)
        print(f'[{kw}] {seg[:520]}')
