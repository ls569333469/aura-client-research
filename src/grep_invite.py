import glob, os, re, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'js')

pats = [r'invite_code', r'inviteCode', r'INVITE_CODE', r'invite-code', r'/invite', r'REWARD', r'reward']
for f in sorted(glob.glob(os.path.join(JS, '*.js'))):
    txt = open(f, encoding='utf-8', errors='ignore').read()
    hits = []
    for p in pats:
        for m in re.finditer(p, txt):
            s = max(0, m.start() - 260)
            e = min(len(txt), m.end() + 320)
            hits.append((m.group(0), txt[s:e].replace('\n', ' ')))
    if hits:
        print('=' * 70)
        print('FILE:', os.path.basename(f), f'({len(hits)} hits)')
        seen = set()
        for g, ctx in hits[:6]:
            key = ctx[:80]
            if key in seen:
                continue
            seen.add(key)
            print(f'  --- [{g}]')
            print('   ', ctx[:520])
