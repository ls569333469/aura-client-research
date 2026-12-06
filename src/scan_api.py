import os, re, json, glob, collections

js_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'js')
paths = collections.defaultdict(set)
for f in glob.glob(os.path.join(js_dir, '*.js')):
    txt = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.finditer(r'"(/api/[A-Za-z0-9_\-/\.\$\{\}:]*)"', txt):
        paths[m.group(1)].add(os.path.basename(f))
print('== /api/ path x chunk ==')
for p in sorted(paths):
    print(f'{p:55s} {sorted(paths[p])[:3]}')
