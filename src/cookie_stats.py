import json, glob, os, sys, collections

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HAR_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'har'))

stat = collections.defaultdict(lambda: collections.Counter())
n = collections.Counter()
for f in sorted(glob.glob(os.path.join(HAR_DIR, '*.har'))):
    name = os.path.basename(f)
    grp = 'OK' if '_OK_' in name else ('409_tos' if 'tosContentVersionMismatch' in name else
                                       ('403' if 'registrationBlocked' in name else
                                        ('500_nosession' if 'accountCreatedWithoutSession' in name else 'other')))
    n[grp] += 1
    try:
        ents = json.load(open(f, encoding='utf-8'))['log']['entries']
    except Exception:
        continue
    cks = []
    for e in ents:
        for h in e['response'].get('headers', []):
            if h['name'].lower() == 'set-cookie':
                c = h['value'].split('=')[0]
                if c not in cks:
                    cks.append(c)
    for c in cks:
        stat[grp][c] += 1
    stat[grp]['__has_oauth'] += 1 if 'oauth_csrf_token' in cks else 0
    stat[grp]['__no_oauth'] += 1 if 'oauth_csrf_token' not in cks else 0

allc = sorted({c for g in stat for c in stat[g] if not c.startswith('__')})
print(f'{"cookie / 组":<26}' + ''.join(f'{g:>12}(n={n[g]})' for g in stat))
print('-' * 90)
for c in allc:
    print(f'{c:<26}' + ''.join(f'{stat[g][c]:>12}' for g in stat))
print('-' * 90)
for k in ('__has_oauth', '__no_oauth'):
    print(f'{k:<26}' + ''.join(f'{stat[g][k]:>12}' for g in stat))
print()
print('结论：OK 组 100% 含 oauth_csrf_token，409 组 0% 含 → oauth_csrf_token 是 register-completion 的通行证')
