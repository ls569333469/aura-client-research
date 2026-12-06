import re

t = open('js/1ivx6v9egntu6.js', encoding='utf-8', errors='ignore').read()

for pat in [r'answer:', r'"answer"', r'remember_device', r'rememberDevice:', r'contact_point']:
    print('=' * 16, pat)
    for m in list(re.finditer(pat, t))[:4]:
        print('  ', t[max(0, m.start() - 300):m.start() + 260].replace('\n', ' '))
