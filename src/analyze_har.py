"""解析 HAR：把每个账号的请求/响应逐条拉出来，定位与官方前端的差异。"""
import json, os, sys, glob

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HAR_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'har'))

def show_entry(e, idx):
    req = e['request']; res = e['response']
    url = req['url']
    if 'muse.ai/api' not in url and 'hatch' not in url:
        return
    name = url.rsplit('/', 1)[-1]
    print(f'\n  [{idx}] {req["method"]} {name} -> {res["status"]} {res.get("statusText","")}')
    # 请求头（只挑有信息量的）
    keep = ('x-hatch', 'content-type', 'origin', 'referer', 'sec-fetch', 'cookie', 'user-agent', 'accept')
    for h in req.get('headers', []):
        n = h['name'].lower()
        if any(k in n for k in keep):
            v = h['value']
            if n == 'cookie':
                v = '; '.join(sorted(x.split('=')[0].strip() for x in v.split(';')))
                v = f'(names) {v}'
            print(f'      req-hdr {h["name"]}: {v[:160]}')
    pd = req.get('postData', {}).get('text')
    if pd:
        print(f'      req-body: {pd[:400]}')
    # 响应
    for h in res.get('headers', []):
        n = h['name'].lower()
        if n in ('content-type', 'set-cookie', 'x-hatch', 'location'):
            v = h['value']
            if n == 'set-cookie':
                v = v.split('=')[0]
            print(f'      res-hdr {h["name"]}: {v[:120]}')
    txt = (res.get('content', {}).get('text') or '')
    if txt:
        print(f'      res-body: {txt[:500]}')

def main():
    files = sorted(glob.glob(os.path.join(HAR_DIR, '*.har')))
    print(f'HAR 文件数: {len(files)}')
    for f in files:
        print('=' * 70)
        print('FILE:', os.path.basename(f), f'({os.path.getsize(f)//1024} KB)')
        try:
            har = json.load(open(f, encoding='utf-8'))
        except Exception as e:
            print('  解析失败:', e); continue
        ents = har['log']['entries']
        print(f'  条目数: {len(ents)}  总耗时: {sum(e.get("time",0) for e in ents)} ms')
        for i, e in enumerate(ents):
            show_entry(e, i)

if __name__ == '__main__':
    main()
