"""全量提取 APK 源码里的 /hatch/* 端点、邀请码相关、激活状态字段。"""
import json, os, re, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
SRC = r'C:\Users\ls569\Documents\deepseek-harness\default-workspace\muse-re\out\sources'
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'extract_apk.json')

PATH_RE = re.compile(r'"?(/hatch/[a-zA-Z0-9_\-/{}.]+)"?')
INV_RE = re.compile(r'(invite|Invite|INVITE)')
ACT_RE = re.compile(r'(activation|Activation|ACTIVATION)')
WAIT_RE = re.compile(r'(waitlist|Waitlist|WAITLIST)')

found_paths = set()
invite_files = []
act_files = []
wait_files = []

n = 0
for dirpath, _, files in os.walk(SRC):
    for fn in files:
        if not fn.endswith('.java'):
            continue
        p = os.path.join(dirpath, fn)
        try:
            txt = open(p, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        n += 1
        for m in PATH_RE.finditer(txt):
            found_paths.add(m.group(1))
        if INV_RE.search(txt):
            invite_files.append(os.path.relpath(p, SRC))
        if ACT_RE.search(txt):
            act_files.append(os.path.relpath(p, SRC))
        if WAIT_RE.search(txt):
            wait_files.append(os.path.relpath(p, SRC))

print(f'扫描 java 文件: {n}')
print(f'\n=== /hatch/* 路径（{len(found_paths)} 个）===')
for p in sorted(found_paths):
    print('  ', p)

print(f'\n=== 含 invite 的文件（{len(invite_files)}）top 25 ===')
for f in sorted(invite_files)[:25]:
    print('  ', f)

print(f'\n=== 含 activation 的文件（{len(act_files)}）top 20 ===')
for f in sorted(act_files)[:20]:
    print('  ', f)

print(f'\n=== 含 waitlist 的文件（{len(wait_files)}）top 15 ===')
for f in sorted(wait_files)[:15]:
    print('  ', f)

json.dump({'hatch_paths': sorted(found_paths), 'invite_files': sorted(invite_files),
           'activation_files': sorted(act_files), 'waitlist_files': sorted(wait_files)},
          open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n已保存', OUT)
