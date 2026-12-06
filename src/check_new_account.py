"""用刚建好的账号（frl_access_token）查它到底能不能用。"""
import json, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TOKEN = ('FRLA<REDACTED_TOKEN>'
         'oXD2TH44ZANJLPF7i3tnCZAmH8IB5V2Lp0VrQAwcwc2NYSl5ZCOMSnaRsZBKV3719gZDZD')
FRL_ID = '1516026464922582'

try:
    from curl_cffi import requests as cr
except Exception:
    cr = None

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
H = {'User-Agent': UA, 'Accept': 'application/json', 'Authorization': f'Bearer {TOKEN}',
     'Content-Type': 'application/json'}


def get(url, extra=None):
    h = dict(H)
    if extra:
        h.update(extra)
    if cr:
        r = cr.get(url, headers=h, impersonate='chrome131', timeout=40)
        return r.status_code, r.text
    import urllib.request, urllib.error
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=40) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


print('=== web: /api/auth/check ===')
st, t = get('https://muse.ai/api/auth/check')
print(st, t[:500])

print('\n=== app: /hatch/activation_statuses ===')
st, t = get('https://hatch-api.meta.ai/hatch/activation_statuses')
print(st, t[:800])

print('\n=== app: /hatch/viewer/profile ===')
st, t = get('https://hatch-api.meta.ai/hatch/viewer/profile')
print(st, t[:400])

print('\n=== app: /hatch/age_verification/status ===')
st, t = get('https://hatch-api.meta.ai/hatch/age_verification/status')
print(st, t[:400])

print('\n=== app: /hatch/tos_status ===')
st, t = get('https://hatch-api.meta.ai/hatch/tos_status')
print(st, t[:400])
