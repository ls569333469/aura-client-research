"""从最初的分析文档里提取 invite / redeem / access / activation_status 的上下文。"""
import glob, os, re, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
DST = r'D:\Axiangmu\Snow Auto Register网页端'
PATS = ['invite', 'redeem', 'INVITE', 'Redeem', '/access', 'activation_status', 'waitlist']

for f in sorted(glob.glob(os.path.join(DST, '*.md'))):
    name = os.path.basename(f)
    if name.startswith('MUSE-'):      # 我新写的，跳过
        continue
    txt = open(f, encoding='utf-8', errors='ignore').read()
    lines = txt.splitlines()
    hits = []
    for i, ln in enumerate(lines):
        if any(p in ln for p in PATS):
            hits.append(i)
    if not hits:
        continue
    print('=' * 72)
    print('FILE:', name, f'({len(hits)} hits)')
    for i in hits[:10]:
        lo = max(0, i - 2)
        hi = min(len(lines), i + 3)
        print('  ...')
        for j in range(lo, hi):
            mark = '>>' if j == i else '  '
            print(f'  {mark} {lines[j][:200]}')
    print()
