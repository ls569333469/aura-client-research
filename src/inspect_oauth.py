"""看 oauth_csrf_token 的实际值格式，判断能否伪造/复用。"""
import json, glob, os, sys, collections, re

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HAR_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'har'))

rows = []
for f in sorted(glob.glob(os.path.join(HAR_DIR, '*.har'))):
    name = os.path.basename(f)
    try:
        ents = json.load(open(f, encoding='utf-8'))['log']['entries']
    except Exception:
        continue
    info = {'file': name, 'ok': '_OK_' in name}
    for e in ents:
        step = e['request']['url'].rsplit('/', 1)[-1]
        for h in e['response'].get('headers', []):
            if h['name'].lower() != 'set-cookie':
                continue
            raw = h['value']
            cn = raw.split('=')[0]
            if cn == 'oauth_csrf_token':
                info['oauth'] = raw
                info['oauth_step'] = step
            if cn in ('hatch_native_auth_csrf', 'hatch_native_auth_state'):
                info.setdefault(cn, raw)
    if 'oauth' in info:
        rows.append(info)

print(f'有 oauth_csrf_token 的账号: {len(rows)}')
for r in rows[:4]:
    print('\n=== file:', r['file'])
    oauth = r['oauth']
    print('  oauth_csrf_token 原始 set-cookie:', oauth[:600])
    val = oauth.split('=', 1)[1].split(';')[0]
    print('  解码后长度:', len(val), ' 段落数:', len(val.split(':')))
    for i, seg in enumerate(val.split(':')[:6]):
        print(f'    seg[{i}] len={len(seg)} sample={seg[:60]}')
    csrf = r.get('hatch_native_auth_csrf', '')
    cv = csrf.split('=', 1)[1].split(';')[0] if csrf else ''
    print('  csrf cookie 前段:', cv[:60])
    print('  csrf 与 oauth 是否共享片段:',
          cv.split(':')[0][:20] in val if cv else 'n/a')

# 常见格式判断
print('\n=== 格式判断 ===')
fmt_counter = collections.Counter()
for r in rows:
    val = r['oauth'].split('=', 1)[1].split(';')[0]
    if val.startswith('v1:'):
        fmt_counter['hatch v1 三段式（服务端态）'] += 1
    elif val.count('.') == 2 and val[:20].count('e') >= 0 and re.match(r'eyJ', val):
        fmt_counter['JWT（自包含+签名）'] += 1
    elif re.fullmatch(r'[A-Za-z0-9_-]{20,}', val):
        fmt_counter['不透明随机串'] += 1
    else:
        fmt_counter['其它'] += 1
for k, v in fmt_counter.items():
    print(f'  {k}: {v}')
