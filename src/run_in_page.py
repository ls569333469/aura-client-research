"""在真实 Chrome 页面上下文里执行 muse 注册协议（不含前端埋点），用于定位 403 的层。

对比：curl_cffi（伪 TLS） vs 页面 fetch（真 TLS/真 cookie/真 Sec-*），两者都不发 caa-events。
- 页面 fetch 成功 → 缺的是 TLS/HTTP 层指纹
- 页面 fetch 也 403 → 缺的是前端埋点/流程信号
"""
import json, os, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from playwright.sync_api import sync_playwright
from mail215_browser import BrowserMail215

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE', 'https://maliapi.215.im/v1')
DOMAIN = envload.get('MAIL215_DOMAIN') or None
REGION = envload.get('MUSE_REGION', 'JP')
DOB = envload.get('MUSE_DOB', '1990-01-01')
FIRST = envload.get('MUSE_FIRST', 'Yuki')
LAST = envload.get('MUSE_LAST', 'Tanaka')
PROXY = envload.get('PROXY') or None

JS = r"""
async ({step, addr, code, dob, first, last, region}) => {
  const H = {'Content-Type': 'application/json'};
  const post = async (path, body, extra) => {
    const r = await fetch('/api/auth/native' + path, {
      method: 'POST',
      headers: Object.assign({}, H, extra || {}),
      body: JSON.stringify(body === undefined ? {} : body)
    });
    let t = await r.text();
    return {status: r.status, body: t};
  };
  const store = window.__muse = window.__muse || {};
  if (step === 'start') {
    store.wf = crypto.randomUUID();
    await fetch('/api/consent/status', {headers: {'Accept': 'application/json'}});
    const r = await post('/restart', {}, {'X-Hatch-Waterfall-Id': store.wf});
    if (r.status !== 201) return {ok: false, stage: 'restart', r};
    const j = JSON.parse(r.body);
    store.csrf = j.csrf_token;
    store.tos = j.tos.content_version;
    const r2 = await post('/send-otp', {contact_point: addr, region: region},
      {'X-Hatch-Waterfall-Id': store.wf, 'X-Hatch-CSRF-Token': store.csrf,
       'X-Hatch-Caa-Reg-Entry-Point': 'login_home'});
    return {ok: r2.status < 300, stage: 'send-otp', r: r2, wf: store.wf, csrf: store.csrf, tos: store.tos};
  }
  if (step === 'finish') {
    const ex = {'X-Hatch-Waterfall-Id': store.wf, 'X-Hatch-CSRF-Token': store.csrf,
                'X-Hatch-Caa-Reg-Entry-Point': 'login_home'};
    const r1 = await post('/confirm-otp', {otp_code: code, answer: addr, return_to: '/'}, ex);
    if (r1.status >= 300) return {ok: false, stage: 'confirm-otp', r: r1};
    let tosVersion = store.tos;
    try {
      const j = JSON.parse(r1.body);
      if (j.tos && j.tos.content_version) tosVersion = j.tos.content_version;
    } catch (e) {}
    const r2 = await post('/register-completion', {
      date_of_birth: dob, first_name: first, last_name: last,
      tos_content_version: tosVersion, answer: addr, return_to: '/'
    }, ex);
    return {ok: r2.status < 300, stage: 'register-completion', r: r2,
            confirm: r1.body.slice(0, 400)};
  }
  return {ok: false, stage: 'bad-step'};
}
"""


def main():
    with BrowserMail215(API_KEY, MAIL_BASE, proxy=PROXY) as mail:
        print('[0] 创建邮箱 ...')
        st, addr, raw = mail.create(None, None, DOMAIN)
        print(f'    {st} {addr}')
        if not addr:
            print('    失败:', raw[:300]); return

        # 复用同一个浏览器（已过 CF、已挂代理），新开 context 访问 muse
        ctx = mail.browser.new_context(locale='en-US', viewport={'width': 1366, 'height': 900})
        page = ctx.new_page()
        page.goto('https://muse.ai/', wait_until='domcontentloaded', timeout=45000)
        time.sleep(4)
        print('[1] 页面内 restart + send-otp ...')
        r = page.evaluate(JS, {'step': 'start', 'addr': addr, 'code': '', 'dob': DOB,
                               'first': FIRST, 'last': LAST, 'region': REGION})
        print('    ', json.dumps(r, ensure_ascii=False)[:500])
        if not r.get('ok'):
            ctx.close(); return

        print('[2] 等验证码 ...')
        code, rawmsg = mail.wait_code(addr, max_wait=200)
        print('    码 =', code)
        if not code:
            ctx.close(); return

        print('[3] 页面内 confirm-otp + register-completion ...')
        r2 = page.evaluate(JS, {'step': 'finish', 'addr': addr, 'code': code, 'dob': DOB,
                                'first': FIRST, 'last': LAST, 'region': REGION})
        print(json.dumps(r2, ensure_ascii=False)[:1200])
        ctx.close()


if __name__ == '__main__':
    main()
