"""验证：checkpoint/terminate 之后，/api/hatch/* 是否就放行（这是绕开 checkpoint 的关键）。"""
import json, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
LOGIN = os.path.join(HERE, 'last_login.json')

try:
    from curl_cffi import requests as cr
except Exception:
    cr = None

if not os.path.exists(LOGIN):
    print('需要先跑 probe_oidc2.py'); sys.exit(1)

d = json.load(open(LOGIN, encoding='utf-8'))
ck = d['cookies']
COOKIE = '; '.join(f'{k}={v}' for k, v in ck.items())
csrf = next((v for k, v in ck.items() if 'csrf' in k), '')
csrf_tok = csrf.split('.')[0] if '.' in csrf else csrf
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
BASEH = {'User-Agent': UA, 'Accept': 'application/json', 'Cookie': COOKIE,
         'Origin': 'https://muse.ai', 'Referer': 'https://muse.ai/access/invite',
         'Content-Type': 'application/json',
         'X-Hatch-CSRF-Token': csrf_tok}


def call(method, path, body=None):
    url = 'https://muse.ai' + path
    try:
        r = cr.request(method, url, headers=BASEH,
                       json=body if body is not None else ({} if method == 'POST' else None),
                       impersonate='chrome131', timeout=30, allow_redirects=False)
        return r.status_code, r.text, dict(r.headers)
    except Exception as e:
        return 0, f'{type(e).__name__}: {e}', {}


print('=== 0) terminate 之前 ===')
for p in ('/api/hatch/access', '/api/hatch/activation_statuses'):
    st, body, _ = call('GET', p)
    print(f'  {p:<36} -> {st}  {body[:120]}')

print('\n=== 1) checkpoint/terminate（多种参数）===')
variants = [
    '/api/auth/checkpoint/terminate?destination=oidc&return_to=%2Faccess%2Finvite',
    '/api/auth/checkpoint/terminate?destination=oidc',
    '/api/auth/checkpoint/terminate',
]
for v in variants:
    st, body, hdr = call('POST', v)
    print(f'  {v[:70]:<70} -> {st}  {body[:160]}')
    for k, val in hdr.items():
        if k.lower() in ('location', 'set-cookie'):
            print(f'      {k}: {str(val)[:120]}')

print('\n=== 2) terminate 之后 ===')
for p in ('/api/hatch/access', '/api/hatch/activation_statuses', '/api/hatch/invite'):
    st, body, _ = call('GET', p)
    print(f'  {p:<36} -> {st}  {body[:200]}')

print('\n=== 3) oidc/mma/start 之后的接口探索 ===')
for body in ({}, {'code': d.get('last_code', '')}, {'kind': 'use_code'}):
    st, resp, _ = call('POST', '/api/oidc/mma/start', body)
    print(f'  mma/start body={body} -> {st}  {resp[:200]}')

print('\n=== 4) 试 oidc/mma 相关后续端点 ===')
for p in ('/api/oidc/mma/verify', '/api/oidc/mma/confirm', '/api/oidc/mma/callback',
          '/api/oidc/mma/code', '/api/oidc/mma/finish'):
    st, body, _ = call('POST', p, {})
    print(f'  {p:<32} -> {st}  {body[:120]}')
