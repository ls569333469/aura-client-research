import json, time
from playwright.sync_api import sync_playwright

recs = []
KEY = ('/api/auth/native/',)

def on_request(req):
    h = {k.lower(): v for k, v in req.headers.items()}
    recs.append({'kind': 'req', 'method': req.method, 'url': req.url,
                 'h': {k: v for k, v in h.items() if k.startswith('x-hatch') or k in ('content-type',)},
                 'body': (req.post_data or '')[:400]})

def on_response(res):
    u = res.url
    rec = {'kind': 'res', 'status': res.status, 'url': u}
    sh = {k.lower(): v for k, v in res.headers.items()}
    rec['set_cookie'] = sh.get('set-cookie', '')[:300]
    if any(k in u for k in KEY):
        try:
            rec['text'] = res.text()[:900]
        except Exception as e:
            rec['text'] = f'<read-fail {e}>'
    recs.append(rec)

with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True,
                          args=['--disable-blink-features=AutomationControlled'])
    ctx = b.new_context(locale='en-US', viewport={'width': 1280, 'height': 900},
                        timezone_id='America/New_York')
    page = ctx.new_page()
    page.on('request', on_request)
    page.on('response', on_response)
    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
    time.sleep(5)
    inputs = page.query_selector_all('input')
    if inputs:
        inputs[0].fill('user@example.com')
        time.sleep(1)
        btn = page.query_selector('button:has-text("Continue")') or page.query_selector('button[type=submit]')
        if btn:
            btn.click()
            time.sleep(6)
    print('== native 端点响应体 ==')
    for r in recs:
        if r['kind'] == 'res' and any(k in r['url'] for k in KEY):
            print('---', r['status'], r['url'].split('?')[0])
            print('   set-cookie:', r.get('set_cookie'))
            print('   body:', r.get('text'))
    print()
    print('== native 请求 ==')
    for r in recs:
        if r['kind'] == 'req' and any(k in r['url'] for k in KEY):
            print('---', r['method'], r['url'].split('?')[0], json.dumps(r['h'], ensure_ascii=False), r['body'][:250])
    json.dump(recs, open('trace_native.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    b.close()
    print('saved trace_native.json')
