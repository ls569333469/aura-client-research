import glob, os, re, sys

PATS = sys.argv[1:] or ['flow_state']
MAXHIT = 3
BEFORE = 320
AFTER = 480

for pat in PATS:
    print('=' * 24, pat)
    total = 0
    for f in sorted(glob.glob('js/*.js')):
        t = open(f, encoding='utf-8', errors='ignore').read()
        hits = list(re.finditer(re.escape(pat), t))
        if not hits:
            continue
        print(f'## {os.path.basename(f)}  hits={len(hits)}')
        for m in hits[:MAXHIT]:
            print('  ...', t[max(0, m.start() - BEFORE):m.start() + AFTER].replace('\n', ' '))
        total += len(hits)
    print(f'-- total hits: {total}')
