import os, re, json, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = r'D:\Axiangmu\Snow Auto Register\outputs'

pat_ok = re.compile(r'created_age_verification_required|"registration"\s*:\s*"created"|registration=created')
pat_blk = re.compile(r'registrationBlocked|"registration"\s*:\s*"rejected"|registration=rejected')
pat_mode = re.compile(r'(app|web|protocol)[-_ ]?mode|executor\s*"?\s*[:=]\s*"?(\w+)', re.I)
pat_ip = re.compile(r'\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b')
pat_mail = re.compile(r'([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})')

found_ok, found_blk = [], []
for dirpath, _, files in os.walk(ROOT):
    for fn in files:
        if not fn.lower().endswith(('.json', '.txt', '.log', '.md', '.xml')):
            continue
        p = os.path.join(dirpath, fn)
        try:
            if os.path.getsize(p) > 8 * 1024 * 1024:
                continue
            txt = open(p, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        if pat_ok.search(txt):
            found_ok.append((p, txt))
        elif pat_blk.search(txt):
            found_blk.append((p, txt))

print(f'成功记录文件: {len(found_ok)}   被拒记录文件: {len(found_blk)}')
print('\n=== 成功记录明细 ===')
for p, txt in found_ok[:8]:
    rel = os.path.relpath(p, ROOT)
    ips = sorted(set(pat_ip.findall(txt)))[:4]
    mails = sorted(set(pat_mail.findall(txt)))[:3]
    modes = sorted(set(m.lower() for m in re.findall(r'(app_protocol|app_mode|web_mode|protocol|app|web)', txt[:4000]) if m))[:6]
    print(f'--- {rel}')
    print(f'    ips={ips} mails={mails}')
    keys = re.findall(r'(result_code|executor|attempt_mode|transport|mail_provider|domain)[^,\n]{0,60}', txt)
    for k in keys[:8]:
        print('    ', k.strip()[:100])
print('\n=== 被拒记录（前 3 个，看是否同模式）===')
for p, txt in found_blk[:3]:
    rel = os.path.relpath(p, ROOT)
    ips = sorted(set(pat_ip.findall(txt)))[:3]
    mails = sorted(set(pat_mail.findall(txt)))[:2]
    print(f'--- {rel}  ips={ips} mails={mails}')
