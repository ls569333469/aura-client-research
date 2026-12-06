import glob, os, re, collections

# 1) 含下划线的 JSON 键（多为服务端契约字段）
keys = collections.Counter()
for f in glob.glob('js/*.js'):
    t = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.finditer(r'["\']([a-zA-Z][a-zA-Z0-9_]*_[a-zA-Z0-9_]+)["\']', t):
        keys[m.group(1)] += 1
print('== snake_case string keys (top) ==')
for k, c in keys.most_common(200):
    print(f'{k}\t{c}')
