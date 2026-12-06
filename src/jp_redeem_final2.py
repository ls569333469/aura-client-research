"""修复版：点「招待コードを利用」-> 填码 -> 确认 -> 抓真实兑换请求。"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215
from region_batch_har import HarFlow, proxy_for

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
EMAIL = sys.argv[1] if len(sys.argv) > 1 else 'user@example.com'
CODE = sys.argv[2] if len(sys.argv) > 2 else '0I2IH2'
SUBMIT = os.environ.get('SUBMIT', '1') == '1'
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []

JS_SET = """(el, v) => {
  const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  s.call(el, v);
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
}"""


def msgs(mail, addr, retries=4):
    for i in range(retries):
        try:
            st, txt = mail.messages(addr, limit=10)
            return (json.loads(txt).get('data') or {}).get('messages') or []
        except Exception:
            if i == 0:
                try:
                    mail._warmup()
                except Exception:
                    pass
            time.sleep(4)
    return []


def newest(ms):
    return max(((m.get('createdAt') or '') for m in ms), default='')


def code_after(mail, addr, after, tries=14):
    for _ in range(tries):
        for m in sorted(msgs(mail, addr), key=lambda x: x.get('createdAt') or '', reverse=True):
            ts = m.get('createdAt') or ''
            if after and ts <= after:
                break
            mm = re.search(r'(\d{6})', m.get('subject') or '')
            if mm:
                return mm.group(1)
        time.sleep(6)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('jp')) as mail:
    ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()

    def on_req(r):
        if '/hatch' in r.url or '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url, 'body': (r.post_data or '')[:500],
                        'hdr': {k: v for k, v in r.headers.items()
                                if k.lower().startswith(('x-hatch', 'content-type', 'authorization'))}})

    def on_res(r):
        try:
            t = r.text()[:800] if ('/hatch' in r.url or '/api/' in r.url) else ''
        except Exception:
            t = ''
        for x in NET:
            if x['url'] == r.url and 'status' not in x:
                x['status'] = r.status
                x['res'] = t

    page.on('request', on_req)
    page.on('response', on_res)

    f = HarFlow(ctx, 'JP')
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': 'JP'}, 'login_home')
    time.sleep(12)
    c = code_after(mail, EMAIL, before)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': c, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    print('已登录', flush=True)
    page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=60000)
    time.sleep(15)

    page.click('[aria-label="設定"]'); time.sleep(3)
    page.locator('text=設定').last.click(); time.sleep(7)
    page.locator('text=一般').first.click(); time.sleep(4)
    page.locator('text=利用状況').first.click(); time.sleep(7)
    page.locator('text=招待コードを利用').first.click(); time.sleep(6)
    print('邀请码弹窗已打开', flush=True)

    # 用 aria 精确取输入框
    inp = page.query_selector('input[aria-label="招待コード"]')
    if not inp:
        for el in page.query_selector_all('input'):
            aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
            if '招待' in aria:
                inp = el
                break
    if not inp:
        print('未找到输入框'); ctx.close(); sys.exit(1)

    inp.click()
    inp.evaluate(JS_SET, CODE)
    time.sleep(2)
    print('填入:', inp.input_value(), flush=True)
    page.screenshot(path=os.path.join(HERE, 'redeem_dialog_filled.png'), full_page=True)

    if SUBMIT:
        btn = None
        for b in page.query_selector_all('button'):
            if (b.inner_text() or '').strip() == '確認':
                btn = b
                break
        if btn:
            btn.click()
            print('已点 確認', flush=True)
        else:
            print('未找到確認，回车提交', flush=True)
            inp.press('Enter')
        time.sleep(16)
        for dlg in page.query_selector_all('[role="dialog"]'):
            try:
                print('\n兑换结果弹窗:', (dlg.inner_text()[:900] or '').replace('\n', ' | '), flush=True)
            except Exception:
                pass

    print('\n=== 全部相关请求 ===')
    for x in NET:
        u = x['url'].replace('https://muse.ai', '')
        if any(k in u.lower() for k in ('invite', 'redeem', 'usage', 'plan', 'code')):
            print(f"  {x['m']} {u} -> {x.get('status','?')}")
            if x['body']:
                print(f"      REQ: {x['body'][:300]}")
            if x.get('hdr'):
                print(f"      HDR: {x['hdr']}")
            print(f"      RES: {str(x.get('res',''))[:500]}")

    json.dump(NET, open(os.path.join(HERE, 'redeem_net.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    page.screenshot(path=os.path.join(HERE, 'redeem_result.png'), full_page=True)
    ctx.close()
