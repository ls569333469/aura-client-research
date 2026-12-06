import json, http.cookiejar, urllib.request, urllib.error, sys

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
BASE = 'https://muse.ai'
H = {
    'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'ja-JP,ja;q=0.9',
    'Content-Type': 'application/json', 'Origin': BASE, 'Referer': BASE + '/',
    'Sec-Ch-Ua': '"Chromium";v="131", "Not_A Brand";v="24"',
    'Sec-Ch-Ua-Mobile': '?0', 'Sec-Ch-Ua-Platform': '"Windows"',
    'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Dest': 'empty',
}


def new_flow():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    import uuid
    wf = str(uuid.uuid4())
    h = dict(H); h['X-Hatch-Waterfall-Id'] = wf

    def call(path, body=None, extra=None, method='POST'):
        hh = dict(h)
        if extra:
            hh.update(extra)
        data = json.dumps(body if body is not None else {}).encode()
        req = urllib.request.Request(BASE + path, data=data if method == 'POST' else None,
                                     headers=hh, method=method)
        try:
            r = op.open(req, timeout=25)
            return r.status, r.read().decode('utf-8', 'ignore')
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode('utf-8', 'ignore')

    call('/api/consent/status', method='GET')
    st, txt = call('/api/auth/native/restart')
    j = json.loads(txt)
    return lambda path, body=None, extra=None, method='POST': call(path, body, extra, method), j


for region in sys.argv[1:] or ['JP', 'US', 'CN', 'GB']:
    call, j = new_flow()
    hx = {'X-Hatch-CSRF-Token': j['csrf_token'], 'X-Hatch-Caa-Reg-Entry-Point': 'login_home'}
    st, txt = call('/api/auth/native/send-otp',
                   {'contact_point': 'user@example.com', 'region': region}, hx)
    print(f'region={region:3s} -> {st}  {txt[:300]}')
