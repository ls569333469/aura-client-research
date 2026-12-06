#!/usr/bin/env python3
"""指定邮箱跑 muse.ai 纯协议注册（支持 .env / 命令行 / IMAP 自动取码）。

    python run_reg.py                          # 全用 .env（MUSE_EMAIL + MUSE_CODE）
    python run_reg.py --email a@b.com --code 123456 --region JP
    python run_reg.py --email a@b.com --imap imap.qq.com --imap-pass xxx
"""
import argparse, base64, json, os, random, re, string, sys, time, uuid
import http.cookiejar, urllib.request, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload

BASE = 'https://muse.ai'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
HDRS = {
    'User-Agent': UA, 'Accept': '*/*',
    'Content-Type': 'application/json', 'Origin': BASE, 'Referer': BASE + '/',
    'Sec-Ch-Ua': '"Chromium";v="131", "Not_A Brand";v="24"',
    'Sec-Ch-Ua-Mobile': '?0', 'Sec-Ch-Ua-Platform': '"Windows"',
    'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Dest': 'empty',
}


def encode_password(plaintext, key_id, public_key, ts=None):
    from nacl.public import PublicKey, SealedBox
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    ts = ts or int(time.time())
    raw = (bytes.fromhex(public_key.strip())
           if re.fullmatch(r'[0-9a-fA-F]{64}', public_key.strip())
           else base64.b64decode(public_key))
    k = os.urandom(32)
    ct = AESGCM(k).encrypt(b'\x00' * 12, plaintext.encode(), str(ts).encode())
    body, tag = ct[:-16], ct[-16:]
    sealed = SealedBox(PublicKey(raw)).encrypt(k)
    blob = bytes([1, key_id]) + len(sealed).to_bytes(2, 'little') + sealed + tag + body
    return f'#PWD_BROWSER:5:{ts}:{base64.b64encode(blob).decode()}'


def rand_password(n=14):
    return ''.join(random.choice(string.ascii_letters + string.digits + '!@#$%^&*') for _ in range(n))


class Flow:
    def __init__(self, region, proxy=None, delay=0, verbose=True):
        self.cj = http.cookiejar.CookieJar()
        hs = [urllib.request.HTTPCookieProcessor(self.cj)]
        if proxy:
            hs.append(urllib.request.ProxyHandler({'http': proxy, 'https': proxy}))
        self.op = urllib.request.build_opener(*hs)
        self.wf = str(uuid.uuid4())
        self.region = region
        self.csrf = None
        self.tos_version = None
        self.delay = delay
        self.verbose = verbose

    def req(self, path, body=None, entry=None, method='POST'):
        h = dict(HDRS); h['X-Hatch-Waterfall-Id'] = self.wf
        if entry:
            h['X-Hatch-CSRF-Token'] = self.csrf
            h['X-Hatch-Caa-Reg-Entry-Point'] = entry
        data = json.dumps(body if body is not None else {}).encode()
        r = urllib.request.Request(BASE + path, data=data if method == 'POST' else None,
                                   headers=h, method=method)
        try:
            resp = self.op.open(r, timeout=60)
            st, txt = resp.status, resp.read().decode('utf-8', 'ignore')
        except urllib.error.HTTPError as e:
            st, txt = e.code, e.read().decode('utf-8', 'ignore')
        print(f'  {method} {path} -> {st}')
        if self.verbose:
            print('      ', txt[:420].replace('\n', ' '))
        if self.delay:
            time.sleep(self.delay)
        return st, txt

    def bootstrap(self):
        self.req('/api/consent/status', method='GET')
        st, txt = self.req('/api/auth/native/restart')
        if st != 201:
            raise SystemExit('restart 失败')
        j = json.loads(txt)
        self.csrf = j['csrf_token']; self.tos_version = j['tos']['content_version']


def find_code_imap(host, user, pwd, days_back=1):
    import email as emaillib, imaplib
    m = imaplib.IMAP4_SSL(host); m.login(user, pwd); m.select('INBOX')
    since = time.strftime('%d-%b-%Y', time.localtime(time.time() - days_back * 86400))
    typ, data = m.search(None, f'(SINCE "{since}")')
    for i in reversed(data[0].split()[-8:]):
        typ, msg = m.fetch(i, '(RFC822)')
        obj = emaillib.message_from_bytes(msg[0][1])
        blob = str(obj.get('Subject', '')) + '\n'
        if obj.is_multipart():
            for part in obj.walk():
                if part.get_content_type() == 'text/plain':
                    blob += part.get_payload(decode=True).decode('utf-8', 'ignore')
        else:
            blob += obj.get_payload(decode=True).decode('utf-8', 'ignore')
        cands = re.findall(r'\b(\d{6})\b', blob)
        if cands:
            m.logout(); return cands[0]
    m.logout(); return None


def main():
    envload.load()
    ap = argparse.ArgumentParser()
    ap.add_argument('--email', default=None)
    ap.add_argument('--code', default=None)
    ap.add_argument('--region', default=None)
    ap.add_argument('--dob', default=None)
    ap.add_argument('--first', default=None)
    ap.add_argument('--last', default=None)
    ap.add_argument('--password', default=None)
    ap.add_argument('--create', type=int, default=None)
    ap.add_argument('--stop-before-register', action='store_true')
    ap.add_argument('--imap', default=None)
    ap.add_argument('--imap-user', default=None)
    ap.add_argument('--imap-pass', default=None)
    a = ap.parse_args()

    email_ = a.email or envload.get('MUSE_EMAIL')
    if not email_:
        raise SystemExit('缺少邮箱：请在 .env 填 MUSE_EMAIL，或用 --email')
    code = a.code or envload.get('MUSE_CODE')
    region = a.region or envload.get('MUSE_REGION', 'JP')
    dob = a.dob or envload.get('MUSE_DOB', '1990-01-01')
    first = a.first or envload.get('MUSE_FIRST', 'Yuki')
    last = a.last or envload.get('MUSE_LAST', 'Tanaka')
    password = a.password or envload.get('MUSE_PASSWORD') or rand_password()
    create = a.create if a.create is not None else envload.get_int('MUSE_CREATE_ACCOUNT', 0)
    if a.stop_before_register:
        create = 0
    proxy = envload.get('PROXY') or None

    f = Flow(region, proxy=proxy, verbose=bool(envload.get_int('MUSE_VERBOSE', 1)))
    print('[1] bootstrap'); f.bootstrap()

    print('[2] send-otp', email_)
    st, _ = f.req('/api/auth/native/send-otp', {'contact_point': email_, 'region': region}, 'login_home')
    if st not in (200, 201):
        return

    if not code and a.imap:
        print('[3] IMAP 取码 ...')
        for _ in range(20):
            code = find_code_imap(a.imap, a.imap_user or email_, a.imap_pass)
            if code:
                break
            time.sleep(6)
    if not code:
        print('缺验证码：填 .env 的 MUSE_CODE 或 --code'); return

    print('[4] confirm-otp', code)
    st, txt = f.req('/api/auth/native/confirm-otp',
                    {'otp_code': code, 'answer': email_, 'return_to': '/'}, 'login_home')
    if st not in (200, 201):
        return
    j = json.loads(txt)
    if isinstance(j.get('tos'), dict) and j['tos'].get('content_version'):
        f.tos_version = j['tos']['content_version']
    print('    confirm:', json.dumps(j, ensure_ascii=False)[:800])

    enc = j.get('password_encryption')
    if enc:
        print('[4b] confirm-password')
        f.req('/api/auth/native/confirm-password',
              {'password': encode_password(password, enc['key_id'], enc['public_key'])}, 'login_home')

    if not create:
        print('\n停在 confirm 之后（不建号）'); return

    print('[5] register-completion')
    st, txt = f.req('/api/auth/native/register-completion',
                    {'date_of_birth': dob, 'first_name': first, 'last_name': last,
                     'tos_content_version': f.tos_version, 'answer': email_, 'return_to': '/'},
                    'login_home')
    print('\n=== 结果 ===', st, txt[:1200])
    if st in (200, 201):
        print('账号：', email_, ' 密码：', password)


if __name__ == '__main__':
    main()
