"""补查出口 IP 的真实国家归属，并按 ip_country 重出地区表。

ip-api 免费版限速 45 次/分钟 -> 每次间隔 1.5 秒。
用法：
    python ipgeo_backfill.py            # 回填 region_s4.jsonl + 出表
"""
import json, os, sys, time, urllib.request, collections

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'region_s4.jsonl')
CACHE = os.path.join(HERE, 'ip_geo_cache.json')


def load_jsonl(p):
    out = []
    if not os.path.exists(p):
        return out
    for ln in open(p, encoding='utf-8'):
        ln = ln.strip()
        if ln:
            try:
                out.append(json.loads(ln))
            except Exception:
                pass
    return out


def load_cache():
    if os.path.exists(CACHE):
        try:
            return json.load(open(CACHE, encoding='utf-8'))
        except Exception:
            pass
    return {}


def save_cache(c):
    json.dump(c, open(CACHE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def geo(ip, cache):
    if not ip or ip in ('?', 'None'):
        return {'country': '?', 'city': '?'}
    if ip in cache:
        return cache[ip]
    url = f'http://ip-api.com/json/{ip}?fields=status,country,countryCode,city'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'muse-har'}), timeout=15) as r:
            d = json.loads(r.read().decode())
        info = {'country': d.get('countryCode') or '?', 'city': d.get('city') or '?',
                'full': d.get('country') or '?'}
    except Exception as e:
        info = {'country': 'err', 'city': str(e)[:30], 'full': '?'}
    cache[ip] = info
    save_cache(cache)
    time.sleep(1.5)
    return info


def tos_group(v):
    if not v:
        return '-'
    return v.replace('ntm_create_account:', '').split('_meta_account')[0] or '-'


def main():
    rows = load_jsonl(SRC)
    if not rows:
        print('没有数据'); return
    cache = load_cache()
    print(f'回填 {len(rows)} 条记录的 IP 归属 ...', flush=True)

    for r in rows:
        if 'ip_country' not in r:
            info = geo(r.get('ip'), cache)
            r['ip_country'] = info['country']
            r['ip_city'] = info['city']
    # 写回（保留原字段）
    with open(SRC, 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')

    print('\n=== 按「请求地区」出表 ===')
    by_cc = collections.defaultdict(list)
    for r in rows:
        by_cc[r.get('cc')].append(r)
    print(f'{"请求地区":<8}{"成功":<8}{"尝试":<6}{"条款组":<24}{"IP实际国家"}')
    for cc in sorted(by_cc):
        rs = by_cc[cc]
        ok = sum(1 for x in rs if x.get('result') == 'OK')
        grp = sorted({tos_group(x.get('tos_confirm')) for x in rs})
        ctys = sorted({x.get('ip_country') for x in rs})
        print(f'{cc:<8}{ok}       {len(rs):<6}{"/".join(grp)[:22]:<24}{ctys}')

    print('\n=== 按「IP 实际国家」出表（这才是真实判据）===')
    by_ipc = collections.defaultdict(list)
    for r in rows:
        by_ipc[r.get('ip_country')].append(r)
    print(f'{"IP国家":<8}{"成功":<8}{"尝试":<6}{"单次成功率":<12}{"条款组"}')
    for cc in sorted(by_ipc):
        rs = by_ipc[cc]
        ok = sum(1 for x in rs if x.get('result') == 'OK')
        grp = sorted({tos_group(x.get('tos_confirm')) for x in rs})
        print(f'{cc:<8}{ok}       {len(rs):<6}{ok/len(rs)*100:>4.0f}%      {"/".join(grp)[:30]}')

    print('\n=== 条款组 × 结果 ===')
    g = collections.Counter()
    for r in rows:
        g[(tos_group(r.get('tos_confirm')), r.get('result'))] += 1
    for k, v in sorted(g.items()):
        print(f'  {k[0]:<24} {k[1]:<32} {v}')


if __name__ == '__main__':
    main()
