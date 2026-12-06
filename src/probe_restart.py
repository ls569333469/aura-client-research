"""定位 restart 400 的成因：curl_cffi vs urllib × 有代理 vs 无代理。"""
import json, os, sys, time, uuid
import http.cookiejar, urllib.request, urllib.error

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload

try:
    from curl_cffi import requests as curl_requests
except Exception:
    curl_requests = None

BASE = 'https://muse.ai'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
H = {
    'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'en-US,en;q=0.9',
    'Content-Type': 'application/json', 'Origin': BASE, 'Referer': BASE + '/',
    'Sec-Ch-Ua': '"Chromium";v="131", "Not_A Brand";v="24"',
    'Sec-Ch-Ua-Mobile': '?0', 'Sec-Ch-Ua-Platform': '"Windows"',
    'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Dest': 'empty',
}


def run(i, label, proxy, use_curl):
    proxies = {'http': proxy, 'https': proxy} if proxy else None
    print(f'\n=== {i}) {label}  proxy={"yes" if proxy else "no"}  client={"curl_cffi" if use_curl else "urllib"}')
    # 1) consent/status
    if use_curl and curl_requests is not None:
        s = curl_requests.Session(impersonate='chrome131')
        r = s.get(BASE + '/api/consent/status', headers=H, proxies=proxies, timeout=40)
        print('   consent ->', r.status_code, r.text[:120])
    else:
        cj = http.cookiejar.CookieJar()
        hs = [urllib.request.HTTPCookieProcessor(cj)]
        if proxy:
            hs.append(urllib.request.ProxyHandler({'http': proxy, 'https': proxy}))
        op = urllib.request.build_opener(*hs)
        try:
            r = op.open(urllib.request.Request(BASE + '/api/consent/status', headers=H), timeout=40)
            print('   consent ->', r.status, r.read().decode()[:120])
        except Exception as e:
            print('   consent ERR', e)

    h = dict(H); h['X-Hatch-Waterfall-Id'] = str(uuid.uuid4())
    body = json.dumps({}).encode()
    if use_curl and curl_requests is not None:
        r2 = s.request('POST', BASE + '/api/auth/native/restart', headers=h, json={},
                       proxies=proxies, timeout=40, allow_redirects=False)
        print('   restart ->', r2.status_code, r2.text[:220])
    else:
        try:
            r2 = op.open(urllib.request.Request(BASE + '/api/auth/native/restart', data=body, headers=h, method='POST'), timeout=40)
            print('   restart ->', r2.status, r2.read().decode()[:220])
        except urllib.error.HTTPError as e:
            print('   restart ->', e.code, e.read().decode()[:220])
        except Exception as e:
            print('   restart ERR', e)


if __name__ == '__main__':
    envload.load()
    proxy = envload.get('PROXY') or None
    print('proxy from .env:', (proxy[:60] + '...') if proxy else None)
    run(1, 'curl_cffi, 无代理', None, True)
    run(2, 'curl_cffi, 有代理', proxy, True)
    run(3, 'urllib,   无代理', None, False)
    run(4, 'urllib,   有代理', proxy, False)
