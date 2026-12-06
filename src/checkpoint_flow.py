"""完整自助流程：登录 muse -> 触发 checkpoint -> 在 auth.meta.com 用「邮箱+验证码」完成验证
-> 回 muse -> /api/hatch/access 应放行 -> 打开 /invite/<code> 兑现。

这就是"自己完成"的路径：checkpoint 支持邮箱验证码登录，不强制 Facebook/Instagram。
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
NET = []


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
                return mm.group(1), m.get('subject')
        time.sleep(6)
    return None, None


def click_text(page, *words):
    for b in page.query_selector_all('button, a, div[role="button"]'):
        try:
            t = (b.inner_text() or '').strip().lower()
        except Exception:
            continue
        if any(w.lower() in t for w in words) and len(t) < 60:
            try:
                if b.is_visible() and b.is_enabled():
                    b.click()
                    return t
            except Exception:
                pass
    return None


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for(CC)) as mail:
    ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()

    def on_req(r):
        if '/api/' in r.url or 'auth.meta.com' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:300]})

    page.on('request', on_req)

    # 1) 登录 muse（纯协议，拿 hatch_sess）
    print('=== 1) 登录 muse ===', flush=True)
    f = HarFlow(ctx, CC.upper())
    before = newest(msgs(mail, EMAIL))
    f._do('GET', '/api/consent/status')
    f._do('POST', '/api/auth/native/restart')
    st, _ = f._do('POST', '/api/auth/native/send-otp',
                  {'contact_point': EMAIL, 'region': CC.upper()}, 'login_home')
    print('  send-otp:', st, flush=True)
    time.sleep(12)
    c1, subj = code_after(mail, EMAIL, before)
    print('  码:', c1, '|', subj, flush=True)
    f._do('POST', '/api/auth/native/confirm-otp',
          {'otp_code': c1, 'remember_device': True,
           'supports_muse_link_transparency': True,
           'security_key_related_origins': True}, 'login_home')
    st, _ = f._do('POST', '/api/auth/native/select-account',
                  {'account_id': '0', 'remember_device': True,
                   'security_key_related_origins': True}, 'login_home')
    print('  select-account:', st, flush=True)

    # 2) 触发 checkpoint，拿 URL
    print('\n=== 2) 触发 checkpoint ===', flush=True)
    st, txt = f._do('GET', '/api/hatch/access')
    print('  hatch/access:', st, txt[:200], flush=True)
    ck_url = None
    try:
        ck_url = json.loads(txt).get('checkpoint_url')
    except Exception:
        pass
    if not ck_url:
        print('  没有 checkpoint_url（可能已放行）'); 
    print('  checkpoint_url:', ck_url, flush=True)

    # 3) 打开 checkpoint 页（同 ctx），用邮箱完成
    if ck_url:
        print('\n=== 3) 打开 checkpoint 页并尝试邮箱登录 ===', flush=True)
        page.goto(ck_url, wait_until='domcontentloaded', timeout=60000)
        time.sleep(10)
        print('  URL:', page.url)
        print('  文本:', page.inner_text('body')[:500].replace('\n', ' | '), flush=True)

        # 点"Use mobile number or email address"
        clicked = click_text(page, 'mobile number', 'email address', 'use phone or email')
        print('  点击邮箱入口:', clicked, flush=True)
        time.sleep(6)
        print('  新URL:', page.url)
        print('  文本:', page.inner_text('body')[:400].replace('\n', ' | '), flush=True)

        # 填邮箱
        inp = page.query_selector('input[placeholder*="email"], input[placeholder*="Email"], input[type="email"], input')
        if inp:
            inp.click()
            inp.evaluate("""(el, v) => {
                const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
                s.call(el, v);
                el.dispatchEvent(new Event('input',{bubbles:true}));
                el.dispatchEvent(new Event('change',{bubbles:true}));
            }""", EMAIL)
            time.sleep(2)
            print('  输入框值:', inp.input_value(), flush=True)
            c = None
            for _ in range(10):
                for b in page.query_selector_all('button'):
                    if (b.inner_text() or '').strip().lower() in ('continue', 'next') and b.is_enabled():
                        c = b
                        break
                if c:
                    break
                time.sleep(1)
            print('  点继续:', bool(c), flush=True)
            if c:
                c.click()
            time.sleep(12)
            print('  URL:', page.url)
            print('  文本:', page.inner_text('body')[:400].replace('\n', ' | '), flush=True)

            # auth.meta.com 也会发码到邮箱
            b2 = newest(msgs(mail, EMAIL))
            time.sleep(10)
            c2, subj2 = code_after(mail, EMAIL, before, tries=15)
            print('  可能的码(最新):', c2, '|', subj2, flush=True)

            # 填码
            ins = page.query_selector_all('input')
            if ins and c2:
                ins[0].click()
                ins[0].evaluate("""(el, v) => {
                    const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
                    s.call(el, v);
                    el.dispatchEvent(new Event('input',{bubbles:true}));
                    el.dispatchEvent(new Event('change',{bubbles:true}));
                }""", c2)
                time.sleep(2)
                c3 = click_text(page, 'continue', 'next', 'confirm', 'verify')
                print('  点提交:', c3, flush=True)
                time.sleep(15)
                print('  URL:', page.url)
                print('  文本:', page.inner_text('body')[:500].replace('\n', ' | '), flush=True)

        page.screenshot(path=os.path.join(HERE, 'checkpoint_after_login.png'), full_page=True)

        # 4) 回 muse 看是否放行
        print('\n=== 4) 回 muse 验证 ===', flush=True)
        st, txt = f._do('GET', '/api/hatch/access')
        print('  hatch/access:', st, txt[:250], flush=True)

        print(f'\n=== 5) 打开 /invite/{CODE} ===', flush=True)
        page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=45000)
        time.sleep(15)
        print('  URL:', page.url)
        print('  文本:', page.inner_text('body')[:700].replace('\n', ' | '), flush=True)
        for b in page.query_selector_all('button'):
            t = (b.inner_text() or '').strip()
            if t:
                print('  button:', t[:50], 'enabled=', b.is_enabled())
        page.screenshot(path=os.path.join(HERE, f'self_invite_{CODE}.png'), full_page=True)

    print('\n=== 请求清单 ===')
    for x in NET[-25:]:
        print(f"  {x['m']} {x['url'].replace('https://muse.ai','')[:80]}  {x['body'][:120]}")
    ctx.close()
