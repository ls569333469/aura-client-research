"""检查用户给的日本"已开户"账号：邮箱是否还有效（能否收码）。"""
import json, os, re, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215

envload.load()
API_KEY = envload.get('MAIL215_API_KEY')
MAIL_BASE = envload.get('MAIL215_BASE')

ACCTS = [
    'user@example.com',
    'user@example.com',
    'user@example.com',
    'user@example.com',
    'user@example.com',
    'user@example.com',
]

with BrowserMail215(API_KEY, MAIL_BASE, proxy=None) as mail:
    for a in ACCTS:
        try:
            st, txt = mail.messages(a, limit=10)
            try:
                ms = (json.loads(txt).get('data') or {}).get('messages') or []
            except Exception:
                ms = []
            print(f'{a:<42} status={st}  mail={len(ms)}', flush=True)
            for m in sorted(ms, key=lambda x: x.get('createdAt') or '', reverse=True)[:3]:
                print(f'    {m.get("createdAt")} | {(m.get("subject") or "")[:44]}')
            if not ms:
                print('    (empty)')
        except Exception as e:
            print(f'{a:<42} ERR {type(e).__name__}: {str(e)[:80]}', flush=True)
        time.sleep(1)
