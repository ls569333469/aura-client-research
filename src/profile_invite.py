"""用你真实的 Chrome profile（已通过 checkpoint）验证 web 端邀请码兑现流程。

步骤：
  1) 先用你的 profile 打开 /invite/<code>，确认能过 checkpoint（应显示"已兑现"或"接受邀请"）
  2) 再在该 profile 内登录我们建的新号（邮箱+验证码）
  3) 再次打开 /invite/<code>，抓完整请求/响应 —— 这就是批量要复现的接口

前置：Chrome 必须全部关闭（profile 不能被占用）。
用法：
  python profile_invite.py 0I2IH2 [新号邮箱]
"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from playwright.sync_api import sync_playwright
from region_batch_har import HarFlow, proxy_for, BASE

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')
CODE = sys.argv[1] if len(sys.argv) > 1 else '0I2IH2'
NEW_EMAIL = sys.argv[2] if len(sys.argv) > 2 else None
HERE = os.path.dirname(os.path.abspath(__file__))
CHROME = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'chrome_tmp'))
NET = []


def msgs_simple(api_key, addr):
    """用 215 HTTP 直连取邮件（不依赖浏览器 CF 上下文）。"""
    from curl_cffi import requests as cr
    h = {'X-API-Key': api_key, 'Accept': 'application/json'}
    try:
        r = cr.get(f'https://maliapi.215.im/v1/messages', params={'address': addr, 'limit': 10},
                   headers=h, impersonate='chrome131', timeout=30)
        return (json.loads(r.text).get('data') or {}).get('messages') or []
    except Exception:
        return []


def main():
    if not os.path.exists(CHROME):
        print('找不到 Chrome profile'); return
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=CHROME, channel='chrome', headless=True,
            args=['--disable-blink-features=AutomationControlled'],
            locale='en-US', viewport={'width': 1440, 'height': 900})
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        def on_req(r):
            if '/api/' in r.url:
                NET.append({'m': r.method, 'url': r.url.split('?')[0],
                            'body': (r.post_data or '')[:400]})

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

        print('=== 1) 用你的 profile 打开邀请链接 ===', flush=True)
        page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=60000)
        time.sleep(15)
        print('  URL:', page.url)
        print('  文本:', page.inner_text('body')[:600].replace('\n', ' | '), flush=True)
        page.screenshot(path=os.path.join(HERE, f'profile_invite_{CODE}.png'), full_page=True)

        print('\n=== 本阶段 API ===')
        for x in NET[-12:]:
            print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:200]}")

        if NEW_EMAIL:
            print(f'\n=== 2) 在该 profile 里登录新号 {NEW_EMAIL} ===', flush=True)
            f = HarFlow(ctx, 'us')
            f._do('GET', '/api/consent/status')
            f._do('POST', '/api/auth/native/restart')
            st, _ = f._do('POST', '/api/auth/native/send-otp',
                          {'contact_point': NEW_EMAIL, 'region': 'US'}, 'login_home')
            print('  send-otp:', st, flush=True)
            time.sleep(12)
            ms = msgs_simple(API_KEY, NEW_EMAIL)
            code = None
            for m in sorted(ms, key=lambda x: x.get('createdAt') or '', reverse=True):
                mm = re.search(r'(\d{6})', m.get('subject') or '')
                if mm:
                    code = mm.group(1)
                    break
            print('  码:', code, '  (来源:', (ms[0].get('subject') if ms else '')[:40], ')', flush=True)
            f._do('POST', '/api/auth/native/confirm-otp',
                  {'otp_code': code, 'remember_device': True,
                   'supports_muse_link_transparency': True,
                   'security_key_related_origins': True}, 'login_home')
            st, txt = f._do('POST', '/api/auth/native/select-account',
                            {'account_id': '0', 'remember_device': True,
                             'security_key_related_origins': True}, 'login_home')
            print('  select-account:', st, flush=True)

            print(f'\n=== 3) 再打开 /invite/{CODE}（这次应能兑现）===', flush=True)
            page.goto(f'https://muse.ai/invite/{CODE}', wait_until='domcontentloaded', timeout=60000)
            time.sleep(18)
            print('  URL:', page.url)
            print('  文本:', page.inner_text('body')[:700].replace('\n', ' | '), flush=True)
            for el in page.query_selector_all('input'):
                try:
                    print('  input:', el.evaluate('e=>({ph:e.placeholder,type:e.type})'))
                except Exception:
                    pass
            for b in page.query_selector_all('button'):
                t = (b.inner_text() or '').strip()
                if t:
                    print('  button:', t[:50], 'enabled=', b.is_enabled())
            page.screenshot(path=os.path.join(HERE, f'profile_invite_new_{CODE}.png'), full_page=True)

        print('\n=== 全部 API ===')
        for x in NET:
            print(f"  {x['m']} {x['url'].replace('https://muse.ai','')} -> {x.get('status','?')}  {str(x.get('res',''))[:250]}")
        json.dump(NET, open(os.path.join(HERE, 'profile_invite_net.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
        print('\n已保存 profile_invite_net.json')
        ctx.close()


if __name__ == '__main__':
    main()
