"""全量提取 web 前端 JS 里所有 API/路由路径，重点找 激活/引导/开通 相关。

不复用之前的 extract_js.json，直接重扫所有 js/*.js，输出完整去重清单并按关键词分类。
"""
import glob, os, re, sys
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
JSDIR = os.path.join(HERE, 'js')

KEY = ['activate', 'activation', 'provision', 'onboard', 'welcome', 'access',
       'invite', 'redeem', 'waitlist', 'tos', 'checkpoint', 'vm', 'setup',
       'verify', 'eligib', 'license', 'entitle', 'qualif', 'grant', 'claim']

paths = defaultdict(set)     # path -> set(files)
raw = set()

files = glob.glob(os.path.join(JSDIR, '*.js'))
print(f'JS 文件: {len(files)}')

for f in files:
    try:
        t = open(f, encoding='utf-8', errors='ignore').read()
    except Exception:
        continue
    # 1) 引号包裹的 /api/... 或 /xxx 路径
    for m in re.finditer(r'["\'`](/api/[A-Za-z0-9_\-./${}%:~*]{1,120})["\'`]', t):
        p = m.group(1)
        paths[p].add(os.path.basename(f))
    # 2) 模板字符串拼接（/api/... 后面跟变量）
    for m in re.finditer(r'["\'`](/api/[A-Za-z0-9_\-./]{1,120})\\?`', t):
        paths[m.group(1)].add(os.path.basename(f))
    # 3) 字符串拼接形式的 "/api/x" + y
    for m in re.finditer(r'"/api/([A-Za-z0-9_\-./]{1,120})"', t):
        paths['/api/' + m.group(1)].add(os.path.basename(f))

print(f'\n=== 全部 /api 路径: {len(paths)} 条 ===')
for p in sorted(paths):
    print(f'  {p:<70} ({len(paths[p])} files)')

print('\n=== 按关键词分组（激活/邀请相关）===')
for k in KEY:
    hits = [p for p in paths if k in p.lower()]
    if hits:
        print(f'\n[{k}]')
        for p in sorted(hits):
            print(f'   {p}')

# 4) 额外：非 /api 的顶层路由（页面路径）
print('\n=== 页面路由候选（/xxx 形式，非 api）===')
routes = set()
for f in files:
    try:
        t = open(f, encoding='utf-8', errors='ignore').read()
    except Exception:
        continue
    for m in re.finditer(r'path:"([^"]{1,80})"', t):
        routes.add(m.group(1))
    for m in re.finditer(r'href:"(/[^"]{1,60})"', t):
        routes.add(m.group(1))
for r in sorted(routes)[:80]:
    print(f'  {r}')
