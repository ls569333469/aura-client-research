import glob, os, re

def scan(pat, limit=4, before=280, after=380):
    print('=' * 18, pat)
    for f in glob.glob('js/*.js'):
        t = open(f, encoding='utf-8', errors='ignore').read()
        hits = list(re.finditer(pat, t))
        if not hits:
            continue
        print('##', os.path.basename(f), len(hits))
        for m in hits[:limit]:
            print('  ', t[max(0, m.start() - before):m.start() + after].replace('\n', ' '))

scan(r'signupsEnabled')
scan(r'date_of_birth')
scan(r'registration_completion|register-completion|registerCompletion')
scan(r'"birthday"')
