"""checkpoint 自助通过（v2）：用文本选择器点「Use mobile number or email」，
填邮箱 -> 收码 -> 完成后回 muse 验证 hatch/access 与邀请码。
"""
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
CC = (sys.argv[2] if len(sys.argv) > 2 else 'us').lower()
CODE = sys.argv[3] if len(sys.argv) > 3 else '0I2IH2'
HERE = os.path.dirname(os.path.abspath(__file__))


def msgs(mail, addr):
    st, txt = mail.messages(addr, limit=10)
    try:
        return (json.loads(txt).get('data') or {}).get('messages') or []
    except Exception:
        return []


def newest(ms):
    return max(((m.get('createdAt') or '') for m in ms), default='')


def code_after(mail, addr, after, tries=15):
    for _ in range(tries):
        for m in sorted(msgs(mail, addr), key=lambda x: x.get('createdAt') or '', reverse=True):
            ts = m.get('createdAt') or ''
            if after and ts <= after:
                break
            mm = re.search(r'(\d{6})', m.get('subject') or '')
            if mm:
                return mm.group(1), m.get('subject'), ts
        time.sleep(6)
    return None, None, None


def set_val(page, el, v):
    el.click()
    el.evaluate("""(el, v) => {
        const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
        s.call(el, v);
        el.dispatchEvent(new Event('input',{bubbles:true}));
        el.dispatchEvent(new Event('change',{bubbles:true}));
    }""", v)
    time.sleep(1.5)


def press_continue(page):
    for _ in range(12):
        for b in page.query_selector_all('button, a, div[role="button"]'):
            try:
                t = (b.inner_text() or '').strip().lower()
            except Exception:
                continue
            if t in ('continue', 'next', 'confirm', 'log in', 'verify') and b.is_visible():
                try:
                    if b.is_enabled():
                        b.click()
                        return t
                except Exception:
                    pass
        time.sleep(1)
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()

    print('=== 1) 登录 muse ===', flush=True)
    f = HarFlow(ctx, CC.upper())
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    f._do('POST', '/api/auth/native/send-otp',
          {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    time.sleep(12)
    c1, s1, _ = code_after(mail, EMAIL, before)
    print('  muse 码:', c1, '|', s1, flush=True)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': c1, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    st, _ = f._do('POST', '/api/auth/native/select-account',
                  {'account_id': '0', 'remember_device': True,
                   'security_key_related_origins': True}, 'login_home')
    print('  select-account:', st, flush=True)

    st, txt = f._do('GET', '/api/hatch/access')
    ck = None
    try:
        ck = json.loads(txt).get('checkpoint_url')
    except Exception:
        pass
    print('  checkpoint:', st, ck, flush=True)
    if not ck:
        print('  已放行，直接去邀请页'); 
        page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=45000)
        time.sleep(14)
        print('  invite 文本:', page.inner_text('body')[:500].replace('\n', ' | '), flush=True)
        ctx.close()
        sys.exit(0)

    print('\n=== 2) 打开 checkpoint -> auth.meta.com ===', flush=True)
    page.goto(ck, wait_until='domcontentloaded', timeout=60000)
    time.sleep(12)
    print('  URL:', page.url)
    print('  文本:', page.inner_text('body')[:400].replace('\n', ' | '), flush=True)

    # 点「Use mobile number or email」——文本选择器
    target = None
    for el in page.query_selector_all('a, span, div, p'):
        try:
            t = (el.inner_text() or '').strip()
        except Exception:
            continue
        if 'mobile number or email' in t.lower() and len(t) < 60:
            target = el
            break
    print('  找到邮箱入口:', bool(target), flush=True)
    if target:
        target.click()
        time.sleep(8)
        print('  URL:', page.url)
        print('  文本:', page.inner_text('body')[:400].replace('\n', ' | '), flush=True)

    # 填邮箱（发码前记录时间戳）
    before2 = newest(msgs(mail, EMAIL))
    inp = None
    for el in page.query_selector_all('input'):
        try:
            ph = (el.evaluate('e=>e.placeholder') or '') + (el.evaluate('e=>e.name') or '')
        except Exception:
            ph = ''
        if 'mobile' in ph.lower() or 'email' in ph.lower() or 'user' in ph.lower():
            inp = el
            break
    if not inp:
        ins = page.query_selector_all('input')
        inp = ins[0] if ins else None
    print('  输入框:', bool(inp), flush=True)
    if inp:
        set_val(page, inp, EMAIL)
        print('  值:', inp.input_value(), flush=True)
        r = press_continue(page)
        print('  点继续:', r, flush=True)
        time.sleep(14)
        print('  URL:', page.url)
        print('  文本:', page.inner_text('body')[:400].replace('\n', ' | '), flush=True)

        print('  等 email 验证码 ...', flush=True)
        c2, s2, ts2 = code_after(mail, EMAIL, before2, tries=18)
        print('  码:', c2, '|', s2, flush=True)
        if c2:
            ins2 = page.query_selector_all('input')
            if ins2:
                set_val(page, ins2[0], c2)
                r2 = press_continue(page)
                print('  点提交:', r2, flush=True)
                time.sleep(18)
                print('  URL:', page.url)
                print('  文本:', page.inner_text('body')[:500].replace('\n', ' | '), flush=True)

    page.screenshot(path=os.path.join(HERE, 'checkpoint_done.png'), full_page=True)

    print('\n=== 3) 回 muse 验证 ===', flush=True)
    st, txt = f._do('GET', '/api/hatch/access')
    print('  hatch/access:', st, txt[:300], flush=True)

    print(f'\n=== 4) /invite/{CODE} ===', flush=True)
    page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=45000)
    time.sleep(16)
    print('  URL:', page.url)
    print('  文本:', page.inner_text('body')[:700].replace('\n', ' | '), flush=True)
    for b in page.query_selector_all('button'):
        t = (b.inner_text() or '').strip()
        if t:
            print('  button:', t[:50], 'enabled=', b.is_enabled())
    page.screenshot(path=os.path.join(HERE, f'checkpoint_invite_{CODE}.png'), full_page=True)
    ctx.close()
