import re

t = open('js/1ivx6v9egntu6.js', encoding='utf-8', errors='ignore').read()

for pat in [r'function iL', r'password_encryption', r'keyId', r'publicKey', r'encryption']:
    print('=' * 16, pat)
    for m in list(re.finditer(pat, t))[:3]:
        print('  ', t[max(0, m.start() - 420):m.start() + 520].replace('\n', ' '))
