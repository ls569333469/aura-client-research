import json, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
rows = json.load(open('us_batch_result.json', encoding='utf-8'))
ok = [r for r in rows if r.get('result') == 'OK']
print(f'轮次 {len(rows)}   成功 {len(ok)}   成功率 {len(ok)/len(rows)*100:.0f}%')
print()
for r in rows:
    print(f"#{r['i']:<2} ip={str(r.get('ip','?')):<17} mail={r.get('mail_status','-')} "
          f"restart={r.get('restart','-')} send={r.get('send_otp','-')} "
          f"confirm={r.get('confirm','-')} register={r.get('register','-')} -> {r.get('result')}")
    print(f"     addr={r.get('addr')}  acct={r.get('acct')}  sec={r.get('sec')}")
ips = [r.get('ip') for r in rows]
print()
print('唯一出口IP数:', len(set(ips)), '/', len(ips))
for ip in sorted(set(ips)):
    print('   ', ip)
