"""完整链路：注册成功 -> 重新登录拿 session -> 打开 onboarding 起名页。

关键假设：register-completion 成功但不下发 hatch_sess，必须再登录一次才能进页面。
"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for
from region_batch_v2 import attempt_once

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
CC = (sys.argv[1] if len(sys.argv) > 1 else 'us').lower()
HERE = os.path.dirname(os.path.abspath(__file__))


def login_then_open(mail, addr, cc):
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()
    f = HarFlow(ctx, cc.upper())
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, t = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': addr, 'region': cc}, 'login_home')
    print(f'  登录 send-otp: {st}  {str(t)[:130]}', flush=True)
    code, _ = mail.wait_code(addr, max_wait=240)
    print(f'  登录码: {code}', flush=True)
    st, t = f._do('POST', '/api/auth/native/confirm-otp',
                  {'otp_code': code, 'remember_device': True,
                   'supports_muse_link_transparency': True,
                   'security_key_related_origins': True}, 'login_home')
    print(f'  confirm-otp: {st}  {str(t)[:180]}', flush=True)
    if 'account_selection_required' in str(t):
        st, t = f._do('POST', '/api/auth/native/select-account',
                      {'account_id': '0', 'remember_device': True,
                       'security_key_related_origins': True}, 'login_home')
        print(f'  select-account: {st}  {str(t)[:150]}', flush=True)
    print(f'  cookies: {[x["name"] for x in ctx.cookies()]}', flush=True)

    for p in ('/api/auth/native/viewer/name', '/', '/chat'):
        print(f'\n  === 打开 {p} ===', flush=True)
        try:
            page.goto('https://muse.ai' + p, wait_until='domcontentloaded', timeout=45000)
            time.sleep(13)
            print('    URL:', page.url, flush=True)
            body = page.inner_text('body')
            print('    文本:', (body[:450] or '(空白)').replace('\n', ' | '), flush=True)
            kws = ['你想叫我什么', 'What should I call', '名前', 'エージェント', 'チャット', 'Log in']
            hit = [k for k in kws if k in body]
            if hit:
                print(f'    ★ 命中: {hit}', flush=True)
            page.screenshot(path=os.path.join(HERE, f'chain_{p.strip("/").replace("/","_") or "root"}.png'),
                            full_page=True)
        except Exception as e:
            print('    err', type(e).__name__, flush=True)
    ctx.close()


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    print('=== 1) 注册（带重试）===', flush=True)
    row = None
    for i in range(3):
        row = attempt_once(mail, CC, i + 1, i + 1)
        print(f'  try{i+1}: result={row.get("result")} register={row.get("register")}', flush=True)
        if row.get('result') == 'OK':
            break
        time.sleep(3)

    addr = row.get('addr')
    print(f'\n注册结果: {row.get("result")}  账号: {addr}  acct: {row.get("acct")}', flush=True)
    if row.get('result') != 'OK':
        print('注册未成功，退出'); sys.exit(1)

    print('\n=== 2) 登录并尝试进入起名页 ===', flush=True)
    login_then_open(mail, addr, CC)
    print('\n邮箱:', addr, flush=True)
