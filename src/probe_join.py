"""抓 https://muse.ai/join 与登录后的设置页，找邀请码兑现接口。

输出：页面文本、截图、所有 /api/ 请求（含 body）、加载的 JS chunk 列表。
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
HERE = os.path.dirname(os.path.abspath(__file__))

TARGET = sys.argv[1] if len(sys.argv) > 1 else 'https://muse.ai/join'
EMAIL = sys.argv[2] if len(sys.argv) > 2 else None      # 给了就先登录
CC = (sys.argv[3] if len(sys.argv) > 3 else 'us').lower()

NET = []
JSLIST = []


def hook(page):
    def on_req(r):
        if '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:300]})
        if r.url.endswith('.js') or '.js?' in r.url:
            JSLIST.append(r.url.split('/')[-1].split('?')[0])

    def on_res(res):
        for x in NET:
            if x['url'] == res.url.split('?')[0] and 'status' not in x:
                x['status'] = res.status
                try:
                    x['res'] = res.text()[:300]
                except Exception:
                    x['res'] = '<none>'

    page.on('request', on_req)
    page.on('response', on_res)


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    hook(page)

    if EMAIL:
        print(f'=== 先登录 {EMAIL} ===', flush=True)
        f = HarFlow(ctx, CC.upper())
        f.bootstrap()
        st, txt = f._do('POST', '/api/auth/native/send-otp',
                        {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
        print('send-otp:', st, flush=True)
        time.sleep(5)
        st, txt = mail.messages(EMAIL, limit=5)
        import re
        msgs = (json.loads(txt).get('data') or {}).get('messages') or []
        newest = sorted(msgs, key=lambda x: x.get('createdAt') or '', reverse=True)[0]
        code = re.search(r'(\d{6})', newest.get('subject') or '').group(1)
        print('码:', code, flush=True)
        st, txt = f._do('POST', '/api/auth/native/confirm-otp',
                        {'otp_code': code, 'remember_device': True,
                         'supports_muse_link_transparency': True,
                         'security_key_related_origins': True}, 'login_home')
        print('confirm-otp:', st, str(txt)[:200], flush=True)

    print(f'\n=== 打开 {TARGET} ===', flush=True)
    page.goto(TARGET, wait_until='domcontentloaded', timeout=45000)
    time.sleep(6)
    print('  URL:', page.url)
    print('  标题:', page.title())
    txt_body = page.inner_text('body')
    print('  页面文本:', txt_body[:1200].replace('\n', ' | '), flush=True)
    shot = os.path.join(HERE, 'join_page.png')
    page.screenshot(path=shot, full_page=True)
    print('  截图:', shot, flush=True)

    print('\n=== 该页触发的 /api/ 请求 ===')
    for x in NET:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:120]}")
        if x.get('body'):
            print(f'      body: {x["body"]}')

    print('\n=== 该页加载的 JS chunk ===')
    for j in sorted(set(JSLIST)):
        print('  ', j)
    json.dump({'page': page.url, 'text': txt_body[:3000], 'net': NET, 'js': sorted(set(JSLIST))},
              open(os.path.join(HERE, 'join_probe.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    ctx.close()
