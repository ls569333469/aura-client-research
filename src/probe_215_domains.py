"""查 215 账号可用的域名与平台（看能否换成非临时域）。"""
import json, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envload
from mail215_browser import BrowserMail215

envload.load()
key = envload.get('MAIL215_API_KEY')
base = envload.get('MAIL215_BASE', 'https://maliapi.215.im/v1')

with BrowserMail215(key, base) as m:
    for path in ('/platforms', '/domains', '/me/domains', '/accounts/me'):
        st, txt = m._req(path, 'GET')
        print('=' * 18, path, '->', st)
        print(txt[:800])
        print()
