import glob, os, re

pat_mod = re.compile(r'345469')
for f in glob.glob('js/*.js'):
    t = open(f, encoding='utf-8', errors='ignore').read()
    if '345469' in t:
        print('=== module 345469 referenced in', os.path.basename(f))
        for m in list(re.finditer('345469', t))[:2]:
            print(t[max(0, m.start() - 600):m.start() + 300].replace('\n', ' '))
            print('---')

print('\n\n=== i2 definitions across chunks ===')
for f in glob.glob('js/*.js'):
    t = open(f, encoding='utf-8', errors='ignore').read()
    for m in list(re.finditer(r'i2\s*=\s*[^,;]{0,80}', t))[:3]:
        print(os.path.basename(f), '|', m.group(0))
