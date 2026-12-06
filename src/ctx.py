import re, sys

f = 'js/1ivx6v9egntu6.js'
t = open(f, encoding='utf-8', errors='ignore').read()
pats = sys.argv[1:] or ['submitAnswer', 'contact_point', 'contactPoint', 'email_or_phone']
for pat in pats:
    print('=' * 20, pat)
    hits = list(re.finditer(re.escape(pat), t))
    print('count', len(hits))
    for m in hits[:3]:
        s = max(0, m.start() - 450)
        print('---')
        print(t[s:m.start() + 600])
