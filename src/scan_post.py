import re

t = open('js/1ivx6v9egntu6.js', encoding='utf-8', errors='ignore').read()

print('===== fetch(...) call sites =====')
for m in re.finditer(r'fetch\(', t):
    print('---', m.start())
    print(t[max(0, m.start() - 200):m.start() + 260].replace('\n', ' '))

print('===== "send-otp" / action names =====')
for pat in ['"send-otp"', '"confirm-otp"', '"confirm-password"', 'registration', '"register"']:
    hits = list(re.finditer(re.escape(pat), t))
    print('###', pat, len(hits))
    for m in hits[:2]:
        print(t[max(0, m.start() - 260):m.start() + 320].replace('\n', ' '))
