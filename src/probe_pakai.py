"""探测 pakai.io 网页面板：指纹、前端 JS 里的 API 端点、产品目录、暴露面。"""
import json, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
try:
    from curl_cffi import requests as cr
except Exception:
    cr = None

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
BASE = 'https://pakai.io'

print('=== 1) 首页与关键路径 ===')
for p in ('/', '/login', '/register', '/products', '/api', '/docs', '/robots.txt',
          '/sitemap.xml', '/dashboard', '/pricing'):
    try:
        r = cr.get(BASE + p, headers={'User-Agent': UA}, impersonate='chrome131',
                   timeout=25, allow_redirects=False)
        h = {k.lower(): v for k, v in r.headers.items()}
        print(f'  {p:<14} -> {r.status_code}  server={h.get("server","-")}  '
              f'ct={h.get("content-type","-")[:30]}  len={len(r.text)}')
    except Exception as e:
        print(f'  {p:<14} -> ERR {type(e).__name__}')
    time.sleep(0.3)

print('\n=== 2) 前端 JS 里的端点与产品线索 ===')
try:
    r = cr.get(BASE + '/', headers={'User-Agent': UA}, impersonate='chrome131', timeout=25)
    html = r.text
    js_urls = sorted(set(re.findall(r'(?:src|href)="([^"]+\.js[^"]*)"', html)))
    print(f'  JS 文件: {len(js_urls)}')
    for u in js_urls[:12]:
        print('   ', u[:100])
    # 页面内的 API 路径
    paths = sorted(set(re.findall(r'["\'](/(?:api|v1|v2)/[A-Za-z0-9_\-/{}.:]{1,60})["\']', html)))
    print(f'  页面内 API 路径: {len(paths)}')
    for p in paths[:25]:
        print('   ', p)
    # 产品/价格线索
    for kw in ('1B', '31B', 'muse', 'MUSE', 'invite', 'boost', 'chance'):
        hits = re.findall(rf'[^<>]{{0,40}}{kw}[^<>]{{0,40}}', html)
        if hits:
            print(f'  [{kw}] {len(hits)} 处，样例:', hits[0][:100])
except Exception as e:
    print('  抓首页失败:', e)

print('\n=== 3) 下载 JS 并搜端点 ===')
found = set()
for u in js_urls[:6] if 'js_urls' in dir() else []:
    url = u if u.startswith('http') else BASE + u
    try:
        r = cr.get(url, headers={'User-Agent': UA}, impersonate='chrome131', timeout=30)
        for m in re.finditer(r'["\'](/(?:api|v1|v2)/[A-Za-z0-9_\-/{}.:]{1,70})["\']', r.text):
            found.add(m.group(1))
        for m in re.finditer(r'["\'](https?://[A-Za-z0-9.\-]+/[A-Za-z0-9_\-/{}.:]{0,60})["\']', r.text):
            host = m.group(1)
            if 'pakai' in host or 'mwhrnueow' in host:
                found.add(host)
    except Exception:
        pass
    time.sleep(0.3)

print(f'  JS 内发现端点 {len(found)} 个:')
for f in sorted(found)[:30]:
    print('   ', f)
