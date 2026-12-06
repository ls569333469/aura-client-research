"""精确定位设置面板：点侧栏 設定 -> 等菜单 -> 点菜单里的 設定 项 -> 找 一般/使用量/兑换。"""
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


def snapshot(page, tag, limit=40):
    print(f'\n### {tag}', flush=True)
    try:
        txt = page.inner_text('body')
        print('  文本:', (txt[:600] or '(空)').replace('\n', ' | '), flush=True)
    except Exception:
        pass
    n = 0
    for el in page.query_selector_all('button, a, [role="button"], [role="tab"], li'):
        try:
            t = (el.inner_text() or '').strip()
            aria = el.evaluate('e=>e.getAttribute("aria-label")') or ''
            if t or aria:
                print(f'  · {t[:34]!r} {("aria="+aria[:20]) if aria else ""}')
                n += 1
                if n >= limit:
                    break
        except Exception:
            pass


with BrowserMail215(API_KEY, MAIL_BASE, proxy=proxy_for('jp')) as mail:
    ctx = mail.browser.new_context(locale='ja-JP', viewport={'width': 1440, 'height': 900},
                                   ignore_https_errors=True)
    page = ctx.new_page()

    def on_req(r):
        if '/hatch' in r.url or '/api/' in r.url:
            NET.append({'m': r.method, 'url': r.url.split('?')[0],
                        'body': (r.post_data or '')[:250]})

    def on_res(r):
        try:
            t = r.text()[:450] if ('/hatch' in r.url or '/api/' in r.url) else ''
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
    time.sleep(15)

    # 记录点击前的按钮数量
    before_ids = len(page.query_selector_all('button'))
    print(f'点击前按钮数: {before_ids}', flush=True)

    # 点侧栏 設定（aria）
    try:
        page.click('[aria-label="設定"]', timeout=10000)
        print('已点 aria=設定', flush=True)
    except Exception as e:
        print('点 aria=設定 失败:', type(e).__name__, flush=True)

    time.sleep(3)
    snapshot(page, '点側欄設定後', limit=25)

    # 点菜单里文本含「設定」的项（排除带 Ctrl 的那项之外都试）
    cands = []
    for el in page.query_selector_all('button, a, [role="button"]'):
        try:
            t = (el.inner_text() or '').strip()
        except Exception:
            continue
        if t == '設定' or t.startswith('設定') or t == 'Settings':
            cands.append((t, el))
    print(f'\n菜单里"設定"候选: {[c[0] for c in cands]}', flush=True)
    for t, el in cands:
        try:
            el.click()
            print(f'点击 {t!r}', flush=True)
            time.sleep(6)
            snapshot(page, f'点 {t!r} 后', limit=30)
            # 判断是否出现设置面板关键词
            body = page.inner_text('body')
            if any(k in body for k in ('一般', 'General', '使用量', 'Usage', 'アカウント', 'Account')):
                print('  ★ 疑似进入设置面板', flush=True)
                break
        except Exception as e:
            print('  点击失败', type(e).__name__, flush=True)

    # 若面板出现，继续点 一般 / 使用量
    body = page.inner_text('body')
    for label in ('一般', 'General', '使用量', 'Usage', 'プラン', 'Plan'):
        if label in body:
            for el in page.query_selector_all('button, a, [role="button"], [role="tab"], li'):
                try:
                    t = (el.inner_text() or '').strip()
                except Exception:
                    continue
                if label in t and len(t) < 30:
                    try:
                        el.click()
                        print(f'\n>>> 进入 {label!r}', flush=True)
                        time.sleep(5)
                        snapshot(page, f'{label} 面板', limit=30)
                        body = page.inner_text('body')
                        if '招待' in body or 'invite' in body.lower() or 'コード' in body:
                            print('  ★★ 找到邀请码区域', flush=True)
                    except Exception:
                        pass
                    break

    print('\n=== 邀请相关 API ===')
    for x in NET:
        if 'invite' in x['url'].lower() or 'activation' in x['url'].lower() or 'vm' in x['url'].lower():
            print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:260]}")

    page.screenshot(path=os.path.join(HERE, 'settings_v3.png'), full_page=True)
    print('\n截图: settings_v3.png', flush=True)
    ctx.close()
