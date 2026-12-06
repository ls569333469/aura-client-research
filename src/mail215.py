#!/usr/bin/env python3
"""YYDS Mail (maliapi.215.im) 客户端：创建临时邮箱 + 长轮询取验证码。

契约（来自 https://vip.215.im/docs）：
  认证：X-API-Key: AC-<key>（或 Authorization: Bearer <JWT>）
  创建：POST /v1/accounts            {localPart, platformCode?...}  -> address
  取件：GET  /v1/messages?address=<addr>&seen=false&limit=20        （API Key 必须显式 address）
  长轮询：GET /v1/messages/next?address=<addr>&wait=30
  详情：GET  /v1/messages/{id}
  已读：POST /v1/messages/mark-read?address=<addr>
"""
import json, re, sys, time, urllib.parse, urllib.request, urllib.error

# Cloudflare 会按 TLS/JA3 指纹拦 urllib（Error 1010 browser_signature_banned），
# 所以优先用 curl_cffi 并 impersonate 真实 Chrome。
try:
    from curl_cffi import requests as curl_requests
except Exception:
    curl_requests = None

BASE = 'https://maliapi.215.im/v1'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')


class Mail215:
    def __init__(self, api_key: str, base: str = BASE):
        self.key = api_key
        self.base = (base or BASE).rstrip('/')

    def _req(self, path, method='GET', body=None, params=None, timeout=40):
        url = self.base + path
        if params:
            url += '?' + urllib.parse.urlencode(params)
        h = {'accept': 'application/json', 'user-agent': UA, 'X-API-Key': self.key}
        if curl_requests is not None:
            try:
                r = curl_requests.request(
                    method, url, headers=h,
                    json=body if body is not None else None,
                    timeout=timeout, impersonate='chrome131')
                return r.status_code, r.text
            except Exception as e:
                return 0, f'{{"client_error":"{e}"}}'
        # 回退：urllib
        data = None
        if body is not None:
            h['Content-Type'] = 'application/json'
            data = json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            r = urllib.request.urlopen(req, timeout=timeout)
            return r.status, r.read().decode('utf-8', 'ignore')
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode('utf-8', 'ignore')

    def create(self, local_part=None, platform_code=None):
        body = {}
        if local_part:
            body['localPart'] = local_part
        if platform_code:
            body['platformCode'] = platform_code
        st, txt = self._req('/accounts', 'POST', body)
        try:
            j = json.loads(txt)
        except Exception:
            return st, None, txt
        addr = j.get('address') or j.get('email') or (j.get('data') or {}).get('address')
        return st, addr, txt

    def messages(self, address, seen=False, limit=20, q=None):
        p = {'address': address, 'seen': 'false' if not seen else 'true', 'limit': str(limit)}
        if q:
            p['q'] = q
        return self._req('/messages', params=p)

    def next_message(self, address, wait=30):
        return self._req('/messages/next', params={'address': address, 'wait': str(wait)}, timeout=wait + 15)

    def detail(self, msg_id):
        return self._req(f'/messages/{msg_id}')

    def mark_read(self, address):
        return self._req('/messages/mark-read', 'POST', params={'address': address})

    def wait_code(self, address, patterns=(r'\b(\d{6})\b', r'\b(\d{4,8})\b'), max_wait=180):
        """长轮询直到出现验证码，返回 (code, raw_text)。"""
        deadline = time.time() + max_wait
        while time.time() < deadline:
            st, txt = self.next_message(address, wait=30)
            if st == 200 and txt:
                for pat in patterns:
                    m = re.search(pat, txt)
                    if m:
                        return m.group(1), txt
            time.sleep(2)
        return None, None


if __name__ == '__main__':
    import envload
    envload.load()
    key = sys.argv[1] if len(sys.argv) > 1 else envload.get('MAIL215_API_KEY')
    if not key:
        print('用法: python mail215.py AC-your-api-key [localpart]   （或在 .env 里填 MAIL215_API_KEY）')
        sys.exit(1)
    m = Mail215(key, base=envload.get('MAIL215_BASE', 'https://maliapi.215.im/v1'))
    st, addr, txt = m.create(sys.argv[2] if len(sys.argv) > 2 else envload.get('MAIL215_LOCAL_PART'))
    print('create ->', st, 'address =', addr)
    print('raw:', txt[:300])
    if addr:
        print('轮询 30s ...')
        st2, txt2 = m.next_message(addr, wait=30)
        print('next ->', st2, txt2[:300])
