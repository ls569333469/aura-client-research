import sqlite3, sys, os

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
DB = r'D:\Axiangmu\Snow Auto Register\account_manager.db'
print('exists:', os.path.exists(DB), 'size:', os.path.getsize(DB) if os.path.exists(DB) else 0)

con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
cur = con.cursor()
tabs = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print('tables:', len(tabs))
for t in tabs:
    if any(k in t.lower() for k in ('config', 'setting', 'mail', 'cred', 'account')):
        print('  *', t)

print('\n== config-ish rows ==')
for t in tabs:
    low = t.lower()
    if 'config' in low or 'setting' in low:
        try:
            cols = [c[1] for c in cur.execute(f'PRAGMA table_info("{t}")').fetchall()]
            print(f'--- {t} cols={cols}')
            rows = cur.execute(f'SELECT * FROM "{t}"').fetchall()
            for r in rows[:80]:
                print('   ', str(r)[:400])
        except Exception as e:
            print('  err', e)
con.close()
