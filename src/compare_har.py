"""复盘：对比 OK 与失败账号的 HAR，找"我们哪里不满足官方要求"以及可破解点。

产出：
1. 每个 HAR 的关键指纹（状态码序列、tos 版本、cookie 下发顺序、耗时、请求头差异）
2. OK vs 失败 的逐项 diff
3. 结论提示（哪些字段/头/时序是可利用的差异点）
"""
import json, os, sys, glob, re

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HAR_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'har'))

KEY_HDRS = ('x-hatch-waterfall-id', 'x-hatch-csrf-token', 'x-hatch-caa-reg-entry-point',
            'content-type', 'user-agent', 'origin', 'referer', 'sec-fetch-site', 'sec-fetch-mode')


def load(f):
    try:
        return json.load(open(f, encoding='utf-8'))['log']['entries']
    except Exception:
        return []


def summary(f):
    ents = load(f)
    name = os.path.basename(f)
    d = {'file': name, 'entries': len(ents)}
    steps = {}
    tos = {}
    cookies = []
    for e in ents:
        nm = e['request']['url'].rsplit('/', 1)[-1]
        steps[nm] = e['response']['status']
        for h in e['response'].get('headers', []):
            if h['name'].lower() == 'set-cookie':
                ck = h['value'].split('=')[0]
                if ck not in cookies:
                    cookies.append(ck)
        body = e['response'].get('content', {}).get('text', '') or ''
        m = re.search(r'"content_version":"([^"]+)"', body)
        if m:
            tos[nm] = m.group(1)
    d['steps'] = steps
    d['tos'] = tos
    d['set_cookies'] = cookies
    d['total_ms'] = sum(e.get('time', 0) for e in ents)
    # 请求头集合（send-otp 那条）
    req_hdrs = {}
    for e in ents:
        if e['request']['url'].endswith('/send-otp'):
            for h in e['request'].get('headers', []):
                if h['name'].lower() in KEY_HDRS:
                    req_hdrs[h['name']] = h['value']
            break
    d['hdr_keys'] = sorted(req_hdrs)
    # 失败响应体
    for e in ents:
        if e['response']['status'] >= 400:
            d['fail_body'] = (e['response'].get('content', {}).get('text', '') or '')[:200]
            d['fail_at'] = e['request']['url'].rsplit('/', 1)[-1]
    return d


def main():
    files = sorted(glob.glob(os.path.join(HAR_DIR, '*.har')))
    print(f'HAR 文件 {len(files)} 个\n')
    rows = [summary(f) for f in files]
    ok = [r for r in rows if 'OK' in r['file']]
    bad = [r for r in rows if 'OK' not in r['file']]

    print('=== 每个账号的关键指纹 ===')
    for r in rows:
        print(f"{r['file']}")
        print(f"   步骤: {r['steps']}  总耗时 {r['total_ms']:.0f}ms")
        print(f"   tos: {r['tos']}")
        print(f"   下发 cookie: {r['set_cookies']}")
        print(f"   请求头键: {r['hdr_keys']}")
        if r.get('fail_body'):
            print(f"   失败于 {r['fail_at']}: {r['fail_body']}")
        print()

    print('=' * 60)
    print('=== OK vs 失败 逐项对比 ===')
    if not ok or not bad:
        print('样本不足（需要至少各 1 个）')
        return
    o = ok[0]
    for b in bad[:3]:
        print(f'\nOK({o["file"]})  vs  失败({b["file"]})')
        for k in ('steps', 'tos', 'set_cookies', 'hdr_keys'):
            same = o[k] == b[k]
            print(f'  {k}: {"相同" if same else "不同"}')
            if not same:
                print(f'     OK:   {o[k]}')
                print(f'     失败: {b[k]}')
        print(f'  耗时: OK {o["total_ms"]:.0f}ms / 失败 {b["total_ms"]:.0f}ms')
        if b.get('fail_body'):
            print(f'  失败响应: {b["fail_body"]}')


if __name__ == '__main__':
    main()
