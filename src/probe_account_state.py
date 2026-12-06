"""用建号时拿到的 frl_access_token 查账号真实状态（从 HAR 里提取 token）。"""
import json, glob, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HAR_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'har'))

try:
    from curl_cffi import requests as cr
except Exception:
    cr = None

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')


def tokens_from_har():
    out = []
    for f in sorted(glob.glob(os.path.join(HAR_DIR, '*.har'))):
        try:
            ents = json.load(open(f, encoding='utf-8'))['log']['entries']
        except Exception:
            continue
        for e in ents:
            if not e['request']['url'].endswith('/register-completion'):
                continue
            if e['response']['status'] not in (200, 201):
                continue
            body = e['response'].get('content', {}).get('text') or ''
            try:
                j = json.loads(body)
            except Exception:
                continue
            s = j.get('auth_meta_session') or {}
            if s.get('frl_access_token'):
                out.append({'file': os.path.basename(f),
                            'token': s['frl_access_token'],
                            'acct': s.get('frl_account_id')})
    return out


def call(method, url, token, extra=None):
    h = {'User-Agent': UA, 'Accept': 'application/json',
         'Authorization': f'Bearer {token}', 'Origin': 'https://muse.ai',
         'Referer': 'https://muse.ai/'}
    if extra:
        h.update(extra)
    if cr:
        r = cr.request(method, url, headers=h, impersonate='chrome131', timeout=30,
                       json={} if method == 'POST' else None)
        return r.status_code, r.text
    return 0, 'no curl_cffi'


def main():
    toks = tokens_from_har()
    print(f'从 HAR 提取到 {len(toks)} 个 frl_access_token')
    if not toks:
        return
    t = toks[0]
    print(f'样本: {t["file"]}  acct={t["acct"]}  token={t["token"][:30]}...\n')

    probes = [
        ('POST', 'https://muse.ai/api/auth/check'),
        ('GET', 'https://muse.ai/api/auth/session'),
        ('GET', 'https://muse.ai/api/muse/status'),
        ('GET', 'https://muse.ai/api/account/status'),
        ('GET', 'https://muse.ai/api/auth/waitlist/status'),
        ('GET', 'https://muse.ai/api/onboarding/status'),
        ('GET', 'https://hatch-api.meta.ai/hatch/activation_statuses'),
    ]
    for m, u in probes:
        try:
            st, txt = call(m, u, t['token'])
            print(f'{m:4s} {u.replace("https://", ""):<48} -> {st}  {str(txt)[:300]}')
        except Exception as e:
            print(f'{m:4s} {u.replace("https://", ""):<48} -> ERR {type(e).__name__}')
    print('\n--- 再试 cookie 形式（hatch_sess=token）---')
    for m, u in probes[:3]:
        try:
            if cr:
                r = cr.request(m, u, headers={'User-Agent': UA, 'Accept': 'application/json',
                                              'Cookie': f'hatch_sess={t["token"]}',
                                              'Origin': 'https://muse.ai',
                                              'Referer': 'https://muse.ai/'},
                               impersonate='chrome131', timeout=30,
                               json={} if m == 'POST' else None)
                print(f'{m:4s} {u.replace("https://", ""):<48} -> {r.status_code}  {r.text[:250]}')
        except Exception as e:
            print(f'{m:4s} {u.replace("https://", ""):<48} -> ERR {type(e).__name__}')


if __name__ == '__main__':
    main()
