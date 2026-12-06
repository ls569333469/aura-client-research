"""终极：点「招待コードを利用」-> 输入邀请码 -> 抓真实兑换接口与响应。"""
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
HERE = os.path.dirname(os.path.abspath(__file__))
NET = []


def msgs(mail, addr):
    st, txt = mail.messages(addr, limit=10)
    try:
        return (json.loads(txt).get('data') or {}).get('messages') or []
    except Exception:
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
            NET.append({'m': r.method, 'url': r.url,
                        'body': (r.post_data or '')[:400]})

    def on_res(r):
        try:
            t = r.text()[:700] if ('/hatch' in r.url or '/api/' in r.url) else ''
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

    # 打开设置 -> 一般 -> 利用状況
    page.click('[aria-label="設定"]'); time.sleep(3)
    page.locator('text=設定').last.click(); time.sleep(7)
    page.locator('text=一般').first.click(); time.sleep(4)
    page.locator('text=利用状況').first.click(); time.sleep(7)
    print('已到使用量面板', flush=True)

    # 点「招待コードを利用」
    hit = False
    for lab in ('招待コードを利用', '招待コード', 'コードを利用', 'Redeem'):
        try:
            loc = page.locator(f'text={lab}').first
            if loc.count() > 0:
                loc.click()
                hit = True
                print(f'已点 {lab!r}', flush=True)
                break
        except Exception as e:
            print(f'  {lab} 失败 {type(e).__name__}', flush=True)
    if not hit:
        print('没点到 招待コードを利用', flush=True)
    time.sleep(6)

    # dump 弹窗
    print('\n=== 点击后弹窗 ===')
    for dlg in page.query_selector_all('[role="dialog"]'):
        try:
            print('  TEXT:', (dlg.inner_text()[:900] or '').replace('\n', ' | '), flush=True)
            for el in dlg.query_selector_all('input, button, textarea'):
                t = (el.inner_text() or '').strip()
                ph = el.evaluate('e=>e.placeholder') or ''
                aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
                if t or ph or aria:
                    print(f'    · tag={el.evaluate("e=>e.tagName")} {t[:30]!r} ph={ph[:26]!r} aria={aria[:18]!r}')
        except Exception:
            pass

    # 填码并提交
    target = None
    for inp in page.query_selector_all('input'):
        try:
            ph = (inp.evaluate('e=>e.placeholder') or '') + (inp.evaluate('e=>e.getAttribute("aria-label")') or '')
        except Exception:
            ph = ''
        if 'コード' in ph or 'code' in ph.lower() or '招待' in ph:
            target = inp
            break
    if not target:
        ins = page.query_selector_all('input')
        target = ins[0] if ins else None

    if target:
        print(f'\n输入框 placeholder 已定位，填 {CODE}', flush=True)
        target.click()
        target.evaluate("""(el,v)=>{const s=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
            s.call(el,v);el.dispatchEvent(new Event('input',{bubbles:true}));
            el.dispatchEvent(new Event('change',{bubbles:true});}""".replace('{bubbles:true});}', '{bubbles:true});}'), CODE)
        time.sleep(2)
        print('  已填入:', target.input_value(), flush=True)
        sub = None
        for b in page.query_selector_all('button'):
            t = (b.inner_text() or '').strip()
            if t in ('確認', '兑换', '兌換', 'Redeem', 'Confirm', '適用', '適用する', '送信'):
                sub = b
                break
        if sub:
            sub.click()
            print('  已提交', flush=True)
        else:
            print('  未找到提交按钮，尝试回车', flush=True)
            target.press('Enter')
        time.sleep(14)
        for dlg in page.query_selector_all('[role="dialog"]'):
            print('\n兑换后弹窗:', (dlg.inner_text()[:900] or '').replace('\n', ' | '), flush=True)

    print('\n=== 关键请求（invite/redeem）===')
    for x in NET:
        u = x['url'].replace('https://muse.ai', '')
        if any(k in u.lower() for k in ('invite', 'redeem', 'usage', 'plan')):
            print(f"  {x['m']} {u} -> {x.get('status','?')}")
            print(f"      req: {x['body'][:260]}")
            print(f"      res: {str(x.get('res',''))[:400]}")

    page.screenshot(path=os.path.join(HERE, 'redeem_final.png'), full_page=True)
    json.dump(NET, open(os.path.join(HERE, 'redeem_net.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('\n已保存 redeem_net.json')
    ctx.close()
