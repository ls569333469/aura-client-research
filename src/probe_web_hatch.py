"""用登录后的 hatch_sess，逐个探测 web 域是否存在 hatch/access/invite 的代理接口。

判断"web 端到底能不能填邀请码"。
"""
import json, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
LOGIN = os.path.join(HERE, 'last_login.json')

try:
    from curl_cffi import requests as cr
except Exception:
    cr = None

if not os.path.exists(LOGIN):
    print('没有 last_login.json，先跑 web_to_hatch.py')
    sys.exit(1)

d = json.load(open(LOGIN, encoding='utf-8'))
ck = d.get('cookies') or {}
email = d.get('email')
print(f'账号: {email}  cookie 数: {len(ck)}  ({", ".join(ck.keys())})')

COOKIE = '; '.join(f'{k}={v}' for k, v in ck.items())
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')

PATHS = [
    ('GET', '/api/hatch/access'),
    ('GET', '/api/hatch/access/invite'),
    ('GET', '/api/hatch/invite'),
    ('GET', '/api/hatch/invite_code'),
    ('GET', '/api/hatch/activation_statuses'),
    ('POST', '/api/hatch/invite_code/redeem'),
    ('POST', '/api/hatch/access/invite'),
    ('GET', '/api/access/invite'),
    ('GET', '/api/access'),
    ('GET', '/api/access/waitlist'),
    ('GET', '/api/activation_statuses'),
    ('GET', '/api/hatch/status'),
    ('GET', '/api/me'),
    ('GET', '/api/account'),
]

print('\n=== 逐个探测（带登录 cookie）===')
for m, p in PATHS:
    url = 'https://muse.ai' + p
    h = {'User-Agent': UA, 'Accept': 'application/json', 'Cookie': COOKIE,
         'Origin': 'https://muse.ai', 'Referer': 'https://muse.ai/access/invite',
         'X-Hatch-Waterfall-Id': 'probe'}
    try:
        if m == 'POST':
            r = cr.request(m, url, headers=h, json={'code': '0I2IH2'}, impersonate='chrome131', timeout=25)
        else:
            r = cr.request(m, url, headers=h, impersonate='chrome131', timeout=25)
        body = r.text[:300].replace('\n', ' ')
        print(f'  {m:4s} {p:<32} -> {r.status_code}  {body}')
    except Exception as e:
        print(f'  {m:4s} {p:<32} -> ERR {type(e).__name__}')
