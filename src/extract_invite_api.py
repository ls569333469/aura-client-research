import os, re, sys, json

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
SRC = r'C:\Users\ls569\Documents\deepseek-harness\default-workspace\muse-re\out\sources'
HERE = os.path.dirname(os.path.abspath(__file__))

targets = ['invite_code/redeem', 'invite_code/generate', 'waitlist/join',
           'activation_statuses', 'feature_invites', 'reset_invite_code_redemption']

hits = {t: [] for t in targets}
file_hits = {t: set() for t in targets}

for dirpath, _, files in os.walk(SRC):
    for fn in files:
        if not fn.endswith('.java'):
            continue
        p = os.path.join(dirpath, fn)
        try:
            txt = open(p, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        for t in targets:
            if t in txt:
                file_hits[t].add(os.path.relpath(p, SRC))
                for m in re.finditer(re.escape(t), txt):
                    s = max(0, m.start() - 400)
                    e = min(len(txt), m.end() + 700)
                    hits[t].append((os.path.relpath(p, SRC), txt[s:e].replace('\n', ' ')))

for t in targets:
    print('=' * 70)
    print(f'### {t}   命中文件 {len(file_hits[t])}')
    for f in sorted(file_hits[t])[:6]:
        print('   ', f)
    for f, ctx in hits[t][:2]:
        print(f'\n  [{f}]')
        print('   ', ctx[:900])

json.dump({t: sorted(file_hits[t]) for t in targets},
          open(os.path.join(HERE, 'invite_api_files.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
