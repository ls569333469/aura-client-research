import glob, os, re, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'js')

# 找所有含 invite 的 URL/路径形态，以及 fetch/request 调用点
url_pat = re.compile(r'["\'`]([^"\'`]{0,80}invite[^"\'`]{0,80})["\'`]', re.I)
fetch_pat = re.compile(r'fetch\(|\.request\(|method:"POST"', re.I)

found = []
for f in sorted(glob.glob(os.path.join(JS, '*.js'))):
    txt = open(f, encoding='utf-8', errors='ignore').read()
    for m in url_pat.finditer(txt):
        s = m.group(1)
        if s.startswith('/') or 'http' in s or 'hatch://' in s:
            found.append((os.path.basename(f), s))
print('=== 含 invite 的路径/URL ===')
for f, s in sorted(set(found)):
    print(f'  {f:<28} {s}')

print('\n=== 含 redeem 的 URL ===')
found2 = []
for f in sorted(glob.glob(os.path.join(JS, '*.js'))):
    txt = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.finditer(r'["\'`]([^"\'`]{0,90}redeem[^"\'`]{0,90})["\'`]', txt, re.I):
        s = m.group(1)
        if s.startswith('/') or 'http' in s or 'hatch://' in s or 'api' in s:
            found2.append((os.path.basename(f), s))
for f, s in sorted(set(found2)):
    print(f'  {f:<28} {s}')

print('\n=== invite 附近出现 fetch/POST 的片段 ===')
for f in sorted(glob.glob(os.path.join(JS, '*.js'))):
    txt = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.finditer(r'invite', txt, re.I):
        s = max(0, m.start() - 120)
        e = min(len(txt), m.end() + 180)
        seg = txt[s:e]
        if ('fetch(' in seg or 'POST' in seg or '/api/' in seg or 'hatch-api' in seg):
            print(f'  [{os.path.basename(f)}] {seg[:400]}')
            print()
