import glob, os, re

def show(f, pats, before=250, after=350, limit=3):
    t = open(f, encoding='utf-8', errors='ignore').read()
    print('####', os.path.basename(f))
    for pat in pats:
        hits = list(re.finditer(pat, t))
        print(f'  -- {pat} ({len(hits)})')
        for m in hits[:limit]:
            print('   ', t[max(0, m.start() - before):m.start() + after].replace('\n', ' '))

for f in glob.glob('js/*.js'):
    t = open(f, encoding='utf-8', errors='ignore').read()
    if 'HATCH_CAA_REG_ENTRY_POINT_HEADER' in t and 'X-Hatch' in t:
        show(f, [r'HATCH_CAA_REG_ENTRY_POINT_HEADER[^,;]{0,120}', r'HATCH_WATERFALL_ID_HEADER[^,;]{0,80}', r'hatchAuthActivationSourceHeaders[^}]{0,300}'], 200, 400, 2)
        break

print('\n==== csrf token source ====')
for f in glob.glob('js/*.js'):
    t = open(f, encoding='utf-8', errors='ignore').read()
    for pat in [r'csrf_token', r'csrfToken']:
        hits = list(re.finditer(pat, t))
        if hits:
            print(os.path.basename(f), pat, len(hits))
            for m in hits[:2]:
                print('   ', t[max(0, m.start() - 300):m.start() + 300].replace('\n', ' '))
