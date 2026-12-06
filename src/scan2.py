import re

t = open('js/1ivx6v9egntu6.js', encoding='utf-8', errors='ignore').read()

print('===== i2 definition =====')
for m in re.finditer(r'i2=', t):
    print(t[max(0, m.start() - 300):m.start() + 300].replace('\n', ' '))
    print('---')

print('===== bootstrap =====')
for m in list(re.finditer(r'/bootstrap', t))[:4]:
    print(t[max(0, m.start() - 400):m.start() + 400].replace('\n', ' '))
    print('---')

print('===== csrf HEADER const =====')
for m in list(re.finditer(r'HATCH_CAA_REG_ENTRY_POINT_HEADER|X-Hatch-CSRF-Token|HATCH_WATERFALL_ID_HEADER', t))[:6]:
    print(t[max(0, m.start() - 200):m.start() + 200].replace('\n', ' '))
    print('---')

print('===== password_required / registration_state =====')
for m in list(re.finditer(r'password_required', t))[:3]:
    print(t[max(0, m.start() - 500):m.start() + 300].replace('\n', ' '))
    print('---')
