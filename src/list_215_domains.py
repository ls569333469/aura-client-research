import json, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215

envload.load()
key = envload.get('MAIL215_API_KEY')
base = envload.get('MAIL215_BASE', 'https://maliapi.215.im/v1')

with BrowserMail215(key, base) as m:
    st, txt = m._req('/domains', 'GET')
    j = json.loads(txt)
    rows = j.get('data') or []
    print(f'域名数: {len(rows)}')
    print(f'{"domain":45s} {"public":7s} {"verified":9s} {"mx":5s} {"recv":5s}')
    for r in rows:
        print(f'{r.get("domain",""):45s} {str(r.get("isPublic")):7s} {str(r.get("isVerified")):9s} '
              f'{str(r.get("isMxValid")):5s} {str(r.get("receivingReady")):5s}')

    # 看账户自建邮箱列表（个人域名）
    for path in ('/accounts/me', '/me/webhooks'):
        pass
