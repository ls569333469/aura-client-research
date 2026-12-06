"""对两个第三方 Muse 服务做被动/主动信息收集：端点、技术栈、错误信息、暴露面。

只做只读探测（GET/OPTIONS），不做任何写入或破坏。
"""
import json, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
try:
    from curl_cffi import requests as cr
except Exception:
    cr = None

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')

HOSTS = ['https://mwhrnueow.click', 'https://pakai.io']

PATHS = [
    '/', '/health', '/docs', '/openapi.json', '/api', '/api/docs',
    '/v1', '/v1/balance', '/v1/boost', '/v1/boosts', '/v1/redeem',
    '/v1/redemptions', '/v1/products', '/v1/me', '/v1/user',
    '/robots.txt', '/.well-known/security.txt', '/sitemap.xml',
    '/admin', '/login', '/api/health', '/status', '/metrics',
]

INTEREST = ('server', 'x-powered-by', 'cf-ray', 'cf-cache-status', 'via',
            'x-vercel', 'x-request-id', 'set-cookie', 'content-type',
            'x-ratelimit', 'access-control-allow-origin', 'alt-svc')


def probe(base, path, method='GET'):
    url = base + path
    try:
        r = cr.request(method, url, headers={'User-Agent': UA, 'Accept': '*/*'},
                       impersonate='chrome131', timeout=20,
                       allow_redirects=False)
        hdrs = {k.lower(): v for k, v in r.headers.items()}
        body = r.text[:200].replace('\n', ' ')
        keep = {k: hdrs[k][:90] for k in INTEREST if k in hdrs}
        return r.status_code, keep, body
    except Exception as e:
        return 0, {}, f'{type(e).__name__}: {str(e)[:80]}'


for base in HOSTS:
    print('=' * 78)
    print('HOST:', base)
    print('=' * 78)
    for p in PATHS:
        st, hdrs, body = probe(base, p)
        line = f'  {p:<30} -> {st}'
        print(line, flush=True)
        if hdrs:
            print(f'      hdr: {hdrs}', flush=True)
        if body and st not in (404, 0):
            print(f'      body: {body[:180]}', flush=True)
        time.sleep(0.4)

    # OPTIONS 看允许方法
    st, hdrs, body = probe(base, '/v1/boost', 'OPTIONS')
    print(f'  OPTIONS /v1/boost -> {st}  {hdrs}', flush=True)
    time.sleep(0.4)

    # 错误探测：无 auth 的授权端点，观察错误结构（判断框架）
    for p in ('/v1/balance', '/v1/redeem'):
        st, hdrs, body = probe(base, p)
        print(f'  错误样例 {p}: {st} {body[:150]}', flush=True)
        time.sleep(0.3)
