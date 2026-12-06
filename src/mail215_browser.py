"""用真实 Chrome（playwright）过 Cloudflare 挑战并调用 maliapi.215.im。

Cloudflare 对 maliapi 有 JS 挑战（Just a moment...），urllib/curl_cffi 都过不去；
用真浏览器执行 JS 拿到 cf_clearance 后，再用浏览器上下文的 request 发 API 请求。
"""
import json, os, sys, time

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload

BASE = 'https://maliapi.215.im/v1'


class BrowserMail215:
    def __init__(self, api_key, base=BASE, headless=True, proxy=None):
        self.key = api_key
        self.base = base.rstrip('/')
        self.proxy = proxy
        self.pw = None
        self.browser = None
        self.ctx = None

    def _pw_proxy(self):
        if not self.proxy:
            return None
        from urllib.parse import urlparse, unquote
        u = urlparse(self.proxy)
        cfg = {'server': f'http://{u.hostname}:{u.port or 80}'}
        if u.username:
            cfg['username'] = unquote(u.username)
        if u.password:
            cfg['password'] = unquote(u.password)
        return cfg

    def __enter__(self):
        self.pw = sync_playwright().start()
        kwargs = dict(channel='chrome', headless=True,
                      args=['--disable-blink-features=AutomationControlled'])
        p = self._pw_proxy()
        if p:
            kwargs['proxy'] = p
        self.browser = self.pw.chromium.launch(**kwargs)
        self.ctx = self.browser.new_context(
            locale='en-US', viewport={'width': 1366, 'height': 900},
            timezone_id='America/New_York')
        self._warmup()
        return self

    def __exit__(self, *a):
        try:
            self.browser.close()
        finally:
            self.pw.stop()

    def _warmup(self):
        """触发并等待 Cloudflare 挑战通过。"""
        page = self.ctx.new_page()
        try:
            page.goto(self.base + '/platforms', timeout=45000)
            for _ in range(24):
                title = page.title()
                if 'Just a moment' not in title:
                    break
                time.sleep(1.5)
            print(f'[cf] warmup title = {page.title()!r}')
        except Exception as e:
            print('[cf] warmup error:', e)
        finally:
            page.close()

    def _req(self, path, method='GET', body=None, params=None):
        url = self.base + path
        if params:
            qs = '&'.join(f'{k}={v}' for k, v in params.items())
            url += '?' + qs
        headers = {'X-API-Key': self.key, 'Accept': 'application/json'}
        if method == 'GET':
            r = self.ctx.request.get(url, headers=headers)
        else:
            r = self.ctx.request.post(url, headers=headers, data=json.dumps(body or {}))
        return r.status, r.text()

    def create(self, local_part=None, platform_code=None, domain=None):
        body = {}
        if local_part:
            body['localPart'] = local_part
        if platform_code:
            body['platformCode'] = platform_code
        if domain:
            body['domain'] = domain
        st, txt = self._req('/accounts', 'POST', body)
        try:
            j = json.loads(txt)
        except Exception:
            return st, None, txt
        addr = j.get('address') or (j.get('data') or {}).get('address')
        return st, addr, txt

    def messages(self, address, seen=False, limit=20):
        return self._req('/messages', params={'address': address, 'seen': 'false' if not seen else 'true',
                                              'limit': str(limit)})

    def next_message(self, address, wait=30):
        return self._req('/messages/next', params={'address': address, 'wait': str(wait)})

    def wait_code(self, address, max_wait=200):
        deadline = time.time() + max_wait
        while time.time() < deadline:
            st, txt = self.next_message(address, wait=30)
            if st == 200 and txt:
                code = extract_code(txt, address)
                if code:
                    return code, txt
            time.sleep(2)
        return None, None


def extract_code(text, address=None):
    """从邮件文本里抽 6 位验证码（先剔除邮箱地址/域名，避免把域名里的数字当码）。"""
    import re
    t = text or ''
    if address:
        t = t.replace(address, ' ')
        dom = address.split('@')[-1]
        t = t.replace(dom, ' ')
    # 去掉所有 email 形态与域名形态
    t = re.sub(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+', ' ', t)
    t = re.sub(r'[A-Za-z0-9.-]+\.(?:com|net|org|io|cc|cd|xyz|ccwu|de5|qzz|eu|top|de|cfd|app|mail|engineer|invalid)',
               ' ', t, flags=re.I)
    for pat in (r'(?:code|verification|验证码|認証)[^0-9]{0,30}(\d{4,8})',
                r'(\d{6})\s*(?:is your|是您的|您的验证码)',
                r'\b(\d{6})\b'):
        m = re.search(pat, t, re.I)
        if m:
            return m.group(1)
    return None


if __name__ == '__main__':
    envload.load()
    key = envload.get('MAIL215_API_KEY')
    base = envload.get('MAIL215_BASE', BASE)
    print('key:', (key or '')[:8] + '...', 'base:', base)
    with BrowserMail215(key, base) as m:
        st, addr, raw = m.create(envload.get('MAIL215_LOCAL_PART'), envload.get('MAIL215_PLATFORM_CODE'))
        print('create ->', st, 'address =', addr)
        print('raw:', raw[:300])
