"""全量提取 web 端 JS 里的：API 端点、状态枚举、埋点事件、字段名、路由。"""
import glob, json, os, re, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(HERE, 'js')
OUT = os.path.join(HERE, 'extract_js.json')

files = sorted(glob.glob(os.path.join(JS, '*.js')))
all_txt = {}
for f in files:
    all_txt[os.path.basename(f)] = open(f, encoding='utf-8', errors='ignore').read()

res = {'api': set(), 'routes': set(), 'states': set(), 'events': set(),
       'fields': set(), 'schemes': set(), 'errors': set()}

API_RE = re.compile(r'["\'`](/api/[^"\'`\s]{2,80})["\'`]')
API_TMPL = re.compile(r'["\'`](/api/[^"\'`\s]{2,60})["\'`]')
ROUTE_RE = re.compile(r'["\'`](/access[/a-z_]*|/invite[/a-z${}]*|/settings[/a-z_]*|/chat[/a-z]*)["\'`]')
CHAIN_RE = re.compile(r'"([a-z_]{2,}):([a-z_0-9]+)"')      # schema 里的 "type:name"
EVENT_RE = re.compile(r'i\.([A-Z_0-9]{6,})="([a-z_0-9]{4,})"')
STATE_RE = re.compile(r'"([a-z_]{4,30}_required|[a-z_]{4,30}_blocked|[a-z_]{4,30}_sent|[a-z_]{4,30}_mismatch)"')
ERR_RE = re.compile(r'"([A-Za-z][A-Za-z_]{6,40})":"([a-z ]{6,60})"')
HATCH_SCHEME = re.compile(r'hatch://[a-z_]+')

for name, txt in all_txt.items():
    for m in API_RE.finditer(txt):
        res['api'].add(m.group(1))
    for m in ROUTE_RE.finditer(txt):
        res['routes'].add(m.group(1))
    for m in EVENT_RE.finditer(txt):
        res['events'].add(m.group(2))
    for m in STATE_RE.finditer(txt):
        res['states'].add(m.group(1))
    for m in HATCH_SCHEME.finditer(txt):
        res['schemes'].add(m.group(0))
    for m in CHAIN_RE.finditer(txt):
        res['fields'].add(f'{m.group(1)}:{m.group(2)}')

for k in res:
    res[k] = sorted(res[k])

print('=== /api/ 端点（去重）===')
for a in res['api']:
    print('  ', a)
print(f'\n共 {len(res["api"])} 个\n')

print('=== 路由（/access /invite /settings /chat）===')
for r in res['routes']:
    print('  ', r)
print(f'\n共 {len(res["routes"])} 个\n')

print('=== 状态字符串 ===')
for s in res['states']:
    print('  ', s)
print(f'\n共 {len(res["states"])} 个\n')

print('=== 埋点事件（前 60）===')
for e in res['events'][:60]:
    print('  ', e)
print(f'\n共 {len(res["events"])} 个\n')

print('=== hatch:// scheme ===')
for s in res['schemes']:
    print('  ', s)

json.dump(res, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n已保存', OUT)
