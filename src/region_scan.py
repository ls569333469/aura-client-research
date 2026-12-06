"""Web 通道 region 白名单扫描：每个 region 用独立的 sticky IP 各跑 1 轮。

用法：python region_scan.py SG DE GB
（JP/US 已有结论：JP 403 全灭，US 可建号）
"""
import json, os, sys, time
from urllib.parse import urlparse, unquote

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from run_full import MuseFlow

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
PROXY = envload.get('PROXY') or ''
DOB = envload.get('MUSE_DOB', '1990-06-15')
FIRST = envload.get('MUSE_FIRST', 'Yuki')
LAST = envload.get('MUSE_LAST', 'Tanaka')

REGIONS = sys.argv[1:] or ['SG', 'DE', 'GB']


def proxy_for(region_code):
    """把 country-xx 换成本次 region，并加唯一 sid 保证独立 IP。"""
    u = urlparse(PROXY)
    user = unquote(u.username or '')
    parts = user.split('-')
    cut = []
    i = 0
    while i < len(parts):
        low = parts[i].lower()
        if low in ('country', 'sid', 'ttl') and i + 1 < len(parts):
            i += 2
            continue
        cut.append(parts[i])
        i += 1
    sid = f'reg{region_code.lower()}{int(time.time())}'
    new_user = '-'.join(cut) + f'-country-{region_code.lower()}-sid-{sid}-ttl-900'
    return f'http://{new_user}:{unquote(u.password or "")}@{u.hostname}:{u.port or 443}'


def ip_of(proxy):
    try:
        from curl_cffi import requests as cr
        r = cr.get('https://api.ipify.org?format=json', impersonate='chrome131',
                   proxies={'http': proxy, 'https': proxy}, timeout=20)
        return json.loads(r.text).get('ip', '?')
    except Exception as e:
        return f'err:{type(e).__name__}'


def run_region(mail, region, addr):
    proxy = proxy_for(region)
    ip = ip_of(proxy)
    f = MuseFlow(region, proxy=proxy, delay=0, verbose=False)
    try:
        f.req('/api/consent/status', method='GET')
        st, txt = f.req('/api/auth/native/restart')
        if st != 201:
            return {'region': region, 'ip': ip, 'result': f'restart {st}'}
        csrf = json.loads(txt)['csrf_token']
        tos = json.loads(txt)['tos']['content_version']
        f.csrf, f.tos_version = csrf, tos
        st, _ = f.req('/api/auth/native/send-otp',
                      {'contact_point': addr, 'region': region}, 'login_home')
        if st not in (200, 201):
            return {'region': region, 'ip': ip, 'result': f'send-otp {st}'}
        code, _ = mail.wait_code(addr, max_wait=200)
        if not code:
            return {'region': region, 'ip': ip, 'result': 'no-code'}
        st, txt = f.req('/api/auth/native/confirm-otp',
                        {'otp_code': code, 'remember_device': True,
                         'supports_muse_link_transparency': True,
                         'security_key_related_origins': True}, 'login_home')
        if st not in (200, 201):
            return {'region': region, 'ip': ip, 'result': f'confirm {st}'}
        j = json.loads(txt)
        if isinstance(j.get('tos'), dict) and j['tos'].get('content_version'):
            f.tos_version = j['tos']['content_version']
        st, txt = f.req('/api/auth/native/register-completion',
                        {'date_of_birth': DOB, 'first_name': FIRST, 'last_name': LAST,
                         'tos_content_version': f.tos_version, 'remember_device': True},
                        'login_home')
        if st in (200, 201):
            return {'region': region, 'ip': ip, 'result': 'OK', 'addr': addr,
                    'acct': json.loads(txt).get('auth_meta_session', {}).get('frl_account_id')}
        try:
            return {'region': region, 'ip': ip, 'result': json.loads(txt).get('type', f'HTTP{st}'), 'addr': addr}
        except Exception:
            return {'region': region, 'ip': ip, 'result': f'HTTP{st}', 'addr': addr}
    except Exception as e:
        return {'region': region, 'ip': ip, 'result': f'EXC {type(e).__name__}'}


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(REGIONS[0])) as mail:
    rows = []
    for region in REGIONS:
        st, addr, raw = mail.create(None, None, None)
        if not addr:
            print(f'{region}: 邮箱创建失败 {st}'); continue
        r = run_region(mail, region, addr)
        r['addr'] = r.get('addr', addr)
        rows.append(r)
        print(f'{region:3s} ip={r.get("ip"):<17} addr={addr} -> {r.get("result")}')
        time.sleep(10)

print('\n=== region 白名单（web 通道）===')
for r in rows:
    print(f'  {r["region"]:3s} {str(r.get("result")):<22} ip={r.get("ip")} acct={r.get("acct","-")}')
json.dump(rows, open('region_scan_result.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
