"""已开户号 -> 点「設定」-> 找「使用量 / 招待コード（兑换邀请码）」入口并抓请求。"""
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
REDEEM = sys.argv[2] if len(sys.argv) > 2 else None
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


def dump_panel(page, tag):
    print(f'\n--- {tag} ---', flush=True)
    try:
        txt = page.inner_text('body')
        print('  文本:', (txt[:700] or '(空)').replace('\n', ' | '), flush=True)
    except Exception:
        pass
    for el in page.query_selector_all('button, a, [role="button"], input'):
        try:
            t = (el.inner_text() or '').strip()
            aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
            ph = el.evaluate('e=>e.placeholder') or ''
            if (t or aria or ph) and len(str(t)) < 50:
                print(f'  [{el.evaluate("e=>e.tagName")}] {str(t)[:34]!r} aria={aria[:20]!r} ph={ph[:20]!r}')
        except Exception:
            pass


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('jp')) as mail:
    ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()

    def on_req(r):
        if '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:300]})

    def on_res(r):
        try:
            t = r.text()[:500] if '/api/' in r.url else ''
        except Exception:
            t = ''
        for x in NET:
            if x['url'] == r.url.split('?')[0] and 'status' not in x:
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
    time.sleep(14)

    # 点「設定」
    clicked = False
    for el in page.query_selector_all('[aria-label="設定"], [aria-label="Settings"]'):
        try:
            el.click()
            clicked = True
            print('已点击 設定', flush=True)
            break
        except Exception as e:
            print('点击失败:', e, flush=True)
    if not clicked:
        print('未找到 設定 按钮，尝试文本', flush=True)
        for el in page.query_selector_all('button, a'):
            t = (el.inner_text() or '').strip()
            if t in ('設定', 'Settings'):
                el.click(); clicked = True
                print('已点击(文本)', flush=True)
                break

    time.sleep(8)
    dump_panel(page, '设置打开后')

    # 往「アカウント/一般/使用量」逐级点
    for label in ('アカウント', 'アカウント設定', '一般', '一般設定', '使用量',
                  'プラン', 'サブスクリプション', '招待', '招待コード', '兌換', 'Redeem'):
        hit = None
        for el in page.query_selector_all('button, a, [role="button"]'):
            t = (el.inner_text() or '').strip()
            if t == label or (label in t and len(t) < 30):
                hit = el
                break
        if hit:
            try:
                hit.click()
                print(f'\n>>> 点击「{label}」', flush=True)
                time.sleep(6)
                dump_panel(page, f'点击 {label} 后')
            except Exception as e:
                print(f'点击 {label} 失败: {e}', flush=True)

    page.screenshot(path=os.path.join(HERE, 'jp_settings_panel.png'), full_page=True)
    print('\n=== API ===')
    for x in NET[-20:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:220]}")

    # 若找到邀请码输入框且有码，尝试兑换
    if REDEEM:
        for inp in page.query_selector_all('input'):
            try:
                ph = (inp.evaluate('e=>e.placeholder') or '') + (inp.evaluate('e=>e.ariaLabel') or '')
            except Exception:
                ph = ''
            if any(k in ph.lower() for k in ('code', 'コード', '招待', 'invite')):
                print(f'\n>>> 找到邀请码输入框 ph={ph!r}，填入 {REDEEM}', flush=True)
                inp.click()
                inp.evaluate("""(el,v)=>{const s=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
                    s.call(el,v);el.dispatchEvent(new Event('input',{bubbles:true}));
                    el.dispatchEvent(new Event('change',{bubbles:true));}""".replace('{bubbles:true));}', '{bubbles:true});}'), REDEEM)
                time.sleep(2)
                for b in page.query_selector_all('button'):
                    t = (b.inner_text() or '').strip()
                    if t in ('確認', '兑换', '兌換', 'Redeem', 'Confirm', '適用') and b.is_enabled():
                        b.click()
                        print(f'>>> 点击提交 {t!r}', flush=True)
                        break
                time.sleep(10)
                dump_panel(page, '兑换后')
                break

    page.screenshot(path=os.path.join(HERE, 'jp_after_redeem.png'), full_page=True)
    ctx.close()
