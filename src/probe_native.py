import json, http.cookiejar, urllib.request, urllib.error

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
BASE = 'https://muse.ai'
WF = '<REDACTED_DEVICE_ID>'

cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def call(path, body=None, extra=None, method='POST'):
    h = {
        'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'en-US,en;q=0.9',
        'Content-Type': 'application/json', 'Origin': BASE, 'Referer': BASE + '/',
        'Sec-Ch-Ua': '"Chromium";v="131", "Not_A Brand";v="24"',
        'Sec-Ch-Ua-Mobile': '?0', 'Sec-Ch-Ua-Platform': '"Windows"',
        'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Dest': 'empty',
        'X-Hatch-Waterfall-Id': WF,
    }
    if extra:
        h.update(extra)
    data = json.dumps(body if body is not None else {}).encode()
    req = urllib.request.Request(BASE + path, data=data if method == 'POST' else None, headers=h, method=method)
    try:
        r = op.open(req, timeout=25)
        return r.status, r.read().decode('utf-8', 'ignore')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'ignore')


st, body = call('/api/consent/status', method='GET')
print('consent/status', st, [f'{c.name}={c.value}' for c in cj])

st, body = call('/api/auth/native/restart')
j = json.loads(body)
print('restart', st, 'csrf=', j.get('csrf_token'), 'tos_version=', j.get('tos', {}).get('content_version'))
csrf = j['csrf_token']
tos_version = j['tos']['content_version']
hx = {'X-Hatch-CSRF-Token': csrf, 'X-Hatch-Caa-Reg-Entry-Point': 'login_home'}

st, body = call('/api/auth/native/send-otp', {'contact_point': 'user@example.com', 'region': 'US'}, hx)
print('send-otp', st, body[:200])

full = {
    'date_of_birth': '1990-01-01', 'first_name': 'A', 'last_name': 'B',
    'tos_content_version': tos_version, 'contact_point': 'user@example.com',
    'answer': 'user@example.com', 'return_to': '/',
}
st, body = call('/api/auth/native/register-completion', full, hx)
print('register-completion(full)', st, body[:400])

minimal = {'date_of_birth': '1990-01-01', 'tos_content_version': tos_version}
st, body = call('/api/auth/native/register-completion', minimal, hx)
print('register-completion(minimal)', st, body[:300])

for pw in ['x', '#PWD_BROWSER:5:1796460418:AAAA']:
    st, body = call('/api/auth/native/confirm-password', {'password': pw}, hx)
    print('confirm-password', repr(pw)[:30], st, body[:200])
