"""下载 pakai.io 的前端 JS，搜产品目录 / 价格 / Muse 相关数据（即使未登录也可能硬编码）。"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
try:
    from curl_cffi import requests as cr
except Exception:
    cr = None

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
BASE = 'https://pakai.io'
HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, 'pakai_js')
os.makedirs(OUTDIR, exist_ok=True)

# 1) 首页拿 JS 列表
r = cr.get(BASE + '/', headers={'User-Agent': UA}, impersonate='chrome131', timeout=25)
js = sorted(set(re.findall(r'(?:src|href)="([^"]+\.js[^"]*)"', r.text)))
print('JS 文件:', len(js))

# 2) 逐个下载
files = []
for u in js:
    url = u if u.startswith('http') else BASE + u
    name = url.split('/')[-1].split('?')[0]
    p = os.path.join(OUTDIR, name)
    try:
        rr = cr.get(url, headers={'User-Agent': UA}, impersonate='chrome131', timeout=40)
        open(p, 'w', encoding='utf-8').write(rr.text)
        files.append(p)
        print(f'  {name[:50]:<50} {len(rr.text)//1024} KB')
    except Exception as e:
        print(f'  {name[:50]:<50} ERR {type(e).__name__}')
    time.sleep(0.3)

# 3) 搜索产品/价格/端点
KW = ['1B', '31B', '10亿', 'token', 'chance', 'boost', 'muse', 'MUSE', 'invite',
      'price', 'USDT', 'product_id', 'productId', 'sku', 'catalog']
print('\n=== 关键词命中 ===')
for f in files:
    txt = open(f, encoding='utf-8', errors='ignore').read()
    hits = {}
    for k in KW:
        n = txt.count(k)
        if n:
            hits[k] = n
    if hits:
        print(f'{os.path.basename(f)}: {hits}')

print('\n=== 提取产品/价格片段 ===')
for f in files:
    txt = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.finditer(r'(product_id|productId|sku|"1B"|"31B"|10亿|chances?|USDT|price)', txt):
        s = max(0, m.start() - 160)
        e = min(len(txt), m.end() + 220)
        seg = txt[s:e].replace('\n', ' ')
        print(f'  [{os.path.basename(f)[:24]}] {seg[:380]}')
        print()
        break

print('\n=== 可能的后端 API 主机 ===')
hosts = set()
for f in files:
    txt = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.finditer(r'https?://[A-Za-z0-9.\-]{6,60}(?:/|")', txt):
        h = m.group(0).rstrip('/"')
        if 'cloudflare' in h or 'google' in h or 'github' in h:
            continue
        hosts.add(h)
for h in sorted(hosts)[:25]:
    print('  ', h)
