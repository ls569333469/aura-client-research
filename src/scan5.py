import glob, os, re, collections

hdr = collections.defaultdict(set)
ck = collections.defaultdict(set)
for f in glob.glob('js/*.js'):
    t = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.finditer(r'"(X-Hatch-[A-Za-z0-9-]+)"', t):
        hdr[m.group(1)].add(os.path.basename(f))
    for m in re.finditer(r'name:\s*"(hatch_[A-Za-z0-9_]+|oauth_[A-Za-z0-9_]+)"', t):
        ck[m.group(1)].add(os.path.basename(f))

print('== headers ==')
for k in sorted(hdr):
    print(k, sorted(hdr[k])[:2])
print('== cookies ==')
for k in sorted(ck):
    print(k, sorted(ck[k])[:2])
