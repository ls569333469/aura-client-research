import json, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = r'D:\Axiangmu\Snow Auto Register\outputs'

def show(rel, maxlen=1200):
    p = os.path.join(ROOT, rel)
    print('=' * 20, rel)
    if not os.path.exists(p):
        print('  missing')
        return
    txt = open(p, encoding='utf-8', errors='ignore').read()
    try:
        j = json.loads(txt)
    except Exception:
        print(txt[:maxlen])
        return
    def walk(o, prefix=''):
        if isinstance(o, dict):
            for k, v in list(o.items())[:40]:
                if isinstance(v, (dict, list)):
                    print(f'  {prefix}{k}: <{type(v).__name__} len={len(v)}>')
                    if isinstance(v, dict):
                        walk(v, prefix + '  ')
                else:
                    s = str(v)
                    print(f'  {prefix}{k}: {s[:120]}')
        elif isinstance(o, list) and o:
            print(f'  {prefix}[0] type={type(o[0]).__name__}')
            if isinstance(o[0], dict):
                walk(o[0], prefix + '  ')
    walk(j)

for rel in ['muse-ua-live-result.json',
            'muse-registration-compare-2026-12-02/comparison.json',
            'muse-registration-compare-2026-12-02/afternoon-success-redacted-record.json']:
    show(rel)
    print()
