"""修好取码（用邮件的 verificationCode 字段 + 最新时间），注册成功的号登录后打开起名页。"""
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


def msgs(mail, addr, retries=4):
    for i in range(retries):
        try:
            st, txt = mail.messages(addr, limit=12)
            return (json.loads(txt).get('data') or {}).get('messages') or []
        except Exception:
            if i == 0:
                try:
                    mail._warmup()
                except Exception:
                    pass
            time.sleep(4)
    return []


def fresh_code(mail, addr, after_ts, tries=14):
    """只认 createdAt > after_ts 的最新 verificationCode。"""
    for _ in range(tries):
        ms = msgs(mail, addr)
        for m in sorted(ms, key=lambda x: x.get('createdAt') or '', reverse=True):
            ts = m.get('createdAt') or ''
            if after_ts and ts <= after_ts:
                break
            vc = m.get('verificationCode')
            if vc:
                return vc, ts, (m.get('subject') or '')[:40]
        time.sleep(6)
    return None, None, None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    print('=== 1) 注册 ===', flush=True)
    row = None
    for i in range(3):
        row = attempt_once(mail, CC, i + 1, i + 1)
        print(f'  try{i+1}: {row.get("result")} register={row.get("register")}', flush=True)
        if row.get('result') == 'OK':
            break
    addr = row.get('addr')
    print(f'  账号: {addr}  acct: {row.get("acct")}', flush=True)
    if row.get('result') != 'OK':
        sys.exit(1)

    # 记录注册邮件时间戳（之后只认更新的）
    ms = msgs(mail, addr)
    last_ts = max(((m.get('createdAt') or '') for m in ms), default='')
    print(f'  注册后最新邮件时间: {last_ts}', flush=True)

    print('\n=== 2) 登录 ===', flush=True)
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()
    f = HarFlow(ctx, CC.upper())
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, t = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': addr, 'region': CC}, 'login_home')
    print(f'  send-otp: {st}  {str(t)[:130]}', flush=True)
    time.sleep(10)
    code, ts, subj = fresh_code(mail, addr, last_ts)
    print(f'  新码: {code} @ {ts} | {subj}', flush=True)
    st, t = f._do('POST', '/api/auth/native/confirm-otp',
                  {'otp_code': code, 'remember_device': True,
                   'supports_muse_link_transparency': True,
                   'security_key_related_origins': True}, 'login_home')
    print(f'  confirm-otp: {st}  {str(t)[:200]}', flush=True)
    if 'account_selection_required' in str(t):
        st, t = f._do('POST', '/api/auth/native/select-account',
                      {'account_id': '0', 'remember_device': True,
                       'security_key_related_origins': True}, 'login_home')
        print(f'  select-account: {st}  {str(t)[:150]}', flush=True)
    print(f'  cookies: {[x["name"] for x in ctx.cookies()]}', flush=True)

    print('\n=== 3) 打开起名页 ===', flush=True)
    for p in ('/api/auth/native/viewer/name', '/', '/chat'):
        print(f'\n  === {p} ===', flush=True)
        page.goto('https://muse.ai' + p, wait_until='domcontentloaded', timeout=45000)
        time.sleep(14)
        print('    URL:', page.url, flush=True)
        body = page.inner_text('body')
        print('    文本:', (body[:450] or '(空白)').replace('\n', ' | '), flush=True)
        kws = ['你想叫我什么', 'What should I call', '名前', 'エージェント', 'チャット', 'Log in', 'Try again']
        hit = [k for k in kws if k in body]
        if hit:
            print(f'    ★ 命中: {hit}', flush=True)
        page.screenshot(path=os.path.join(HERE, f'ok_{p.strip("/").replace("/","_") or "root"}.png'),
                        full_page=True)
    print('\n邮箱:', addr, flush=True)
    ctx.close()
