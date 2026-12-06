import re

t = open('js/1ivx6v9egntu6.js', encoding='utf-8', errors='ignore').read()
for pat in ['answerField', 'setAnswer', 'answer:', 'contact_point:']:
    print('=' * 16, pat)
    for m in list(re.finditer(re.escape(pat), t))[:3]:
        print('  ', t[max(0, m.start() - 350):m.start() + 400].replace('\n', ' '))
