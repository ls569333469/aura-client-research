import json, sys, time
from playwright.sync_api import sync_playwright

OUT = 'trace_login.json'
recs = []
secrets = ('x-hatch-csrf-token', 'cookie', 'authorization', 'x-hatch-waterfall-id',
           'x-hatch-caa-reg-entry-point', 'x-hatch-activation-source')

def on_request(req):
    hdrs = {k.lower(): v for k, v in req.headers.items()}
    recs.append({
        'kind': 'req', 'method': req.method, 'url': req.url,
        'headers': {k: (v[:120] + '...' if len(v) > 120 else v) for k, v in hdrs.items() if k in secrets},
        'post': (req.post_data or '')[:800],
    })

def on_response(res):
    hdrs = {k.lower(): v for k, v in res.headers.items()}
    recs.append({
        'kind': 'res', 'status': res.status, 'url': res.url,
        'set_cookie': hdrs.get('set-cookie', '')[:400],
        'ctype': hdrs.get('content-type', ''),
    })

with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True,
                          args=['--disable-blink-features=AutomationControlled'])
    ctx = b.new_context(locale='en-US', viewport={'width': 1280, 'height': 900},
                        timezone_id='America/New_York')
    page = ctx.new_page()
    page.on('request', on_request)
    page.on('response', on_response)
    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
    time.sleep(6)
    print('URL after load:', page.url)
    print('cookies:', json.dumps(ctx.cookies(), ensure_ascii=False)[:600])
    # 找输入框并填无效邮箱，点 Continue（不会真发码：域名无效）
    try:
        inputs = page.query_selector_all('input')
        print('input count:', len(inputs))
        if inputs:
            inputs[0].fill('user@example.com')
            time.sleep(1)
            btn = page.query_selector('button:has-text("Continue")') or page.query_selector('button[type=submit]')
            print('button found:', bool(btn))
            if btn:
                btn.click()
                time.sleep(6)
    except Exception as e:
        print('interact error:', e)
    print('URL after submit:', page.url)
    print('cookies after:', json.dumps(ctx.cookies(), ensure_ascii=False)[:900])
    params = {}
    for r in recs:
        if r['kind'] == 'req' and ('restart' in r['url'] or 'bootstrap' in r['url'] or 'send-otp' in r['url'] or 'consent' in r['url'] or 'auth/check' in r['url']):
            params[r['url'].split('?')[0]] = r
    print('=== captured key requests ===')
    for k, v in params.items():
        print(k, '|', v['method'], '| headers:', json.dumps(v['headers'], ensure_ascii=False)[:300], '| body:', v['post'][:200])
    json.dump(recs, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('trace saved ->', OUT, 'records:', len(recs))
    b.close()
