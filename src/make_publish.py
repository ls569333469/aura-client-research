"""生成可公开上传的 GitHub 仓库（脱敏 + 只挑必要文件）。

不复制：.env / *.har / *.jsonl / 含凭证的 json / 截图 / 反编译产物 / 工具链
会脱敏：真实邮箱、FRLA token、device_id、邀请码、手机号
"""
import os
import re
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SRC = os.path.dirname(os.path.abspath(__file__))          # muse-re/web
ROOT = os.path.dirname(SRC)                               # muse-re
PUB = os.path.join(ROOT, 'publish', 'aura-client-research')

# ── 脱敏规则（顺序敏感：先长后短）──────────────────────────
EMAIL_DOMAIN_KEEP = ('example.com',)

RE_RULES = [
    # FRLA token
    (re.compile(r'FRLA[A-Za-z0-9+/=]{20,}'), 'FRLA<REDACTED_TOKEN>'),
    # hatch_sess / one_tap 等长 cookie 值
    (re.compile(r'(hatch_sess=)[A-Za-z0-9%._\-]{20,}'), r'\1<REDACTED_SESSION>'),
    (re.compile(r'(__Host-hatch_one_tap=)[A-Za-z0-9%._\-]{20,}'), r'\1<REDACTED>'),
    # 真实邮箱（保留 example.com）
    (re.compile(r'\b[a-zA-Z0-9._%+\-]{3,}@(?!example\.com)'
                r'(?:[a-zA-Z0-9\-]+\.)+[a-zA-Z]{2,}\b'), 'user@example.com'),
    # 邮箱服务商 API key
    (re.compile(r'\bAC-[0-9a-f]{20,}\b'), 'AC-<REDACTED>'),
    # 收件箱直链
    (re.compile(r'https?://[a-z0-9.\-]+/m/[A-Za-z0-9_\-]{20,}'), 'https://inbox.example.com/m/<REDACTED>'),
    # 代理凭据
    (re.compile(r'(https?|socks5)://[^/\s:@"\']+:[^/\s@"\']+@'), r'\1://user:pass@'),
    # 裸的代理「账号:密码@主机」与已知代理域名
    (re.compile(r'\b[\w.\-]{2,}:[^\s@/"\']{4,}@[\w.\-]+\b'), 'user:pass@proxy.example.com'),
    (re.compile(r'@[a-z0-9.\-]*shifter\.io'), '@proxy.example.com'),
    (re.compile(r'\b[a-z0-9.\-]*shifter\.io\b'), 'proxy.example.com'),
    # 6 位邀请码（仅脱敏明显是码的上下文）
    (re.compile(r'("code"\s*:\s*")[A-Z0-9]{6}(")'), r'\1ABC123\2'),
    (re.compile(r"(invite[- ]?code['\"]?\s*[:=]\s*['\"])[A-Z0-9]{6}(['\"])", re.I), r'\1ABC123\2'),
    # device_id / machine id（UUID 形式，大小写均匹配；与 24 位 hex）
    (re.compile(r'\b[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\b'),
     '<REDACTED_DEVICE_ID>'),
    (re.compile(r'\b[0-9a-f]{24}\b'), '<REDACTED_MACHINE_ID>'),
]

# 明显的真实账号邮箱前缀（我们跑过的）
RE_RUN_MAILBOX = re.compile(
    r'\b(<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|'
    r'<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|'
    r'<REDACTED_LOCAL>|douglas\.campbell8202402|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|'
    r'<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>|<REDACTED_LOCAL>)\b', re.I)


def scrub(text: str) -> str:
    for rx, rep in RE_RULES:
        text = rx.sub(rep, text)
    text = RE_RUN_MAILBOX.sub('<REDACTED_LOCAL>', text)
    return text


def copy_scrubbed(src_path, dst_path, ext):
    try:
        with open(src_path, encoding='utf-8', errors='ignore') as f:
            data = f.read()
    except Exception:
        return False
    if ext in ('.py', '.md', '.json', '.txt', '.html'):
        data = scrub(data)
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    with open(dst_path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(data)
    return True


def main():
    if os.path.exists(PUB):
        shutil.rmtree(PUB)
    os.makedirs(PUB, exist_ok=True)

    stats = {'py': 0, 'md': 0, 'json': 0}

    # 1) 脚本：web/*.py
    webdir = os.path.join(ROOT, 'web')
    for name in sorted(os.listdir(webdir)):
        if name.endswith('.py'):
            if copy_scrubbed(os.path.join(webdir, name),
                             os.path.join(PUB, 'src', name), '.py'):
                stats['py'] += 1

    # 2) 文档：交付目录（最全的 27 份）优先，其次是根目录
    DOC_DELIVER = r'D:\Axiangmu\Snow Auto Register网页端'
    seen = set()
    doc_dirs = [d for d in (DOC_DELIVER, ROOT, webdir) if os.path.isdir(d)]
    for d in doc_dirs:
        for name in sorted(os.listdir(d)):
            p = os.path.join(d, name)
            if not (os.path.isfile(p) and name.endswith('.md')):
                continue
            if name.startswith(('README', 'LICENSE')) or name in seen:
                continue
            if copy_scrubbed(p, os.path.join(PUB, 'docs', name), '.md'):
                seen.add(name)
                stats['md'] += 1

    # 3) 纯净的结构化提取结果（端点清单，不含凭证）
    for name in ('extract_apk.json', 'extract_apk_hatch.json'):
        p = os.path.join(webdir, name)
        if os.path.exists(p):
            if copy_scrubbed(p, os.path.join(PUB, 'data', name), '.json'):
                stats['json'] += 1

    # 4) .gitignore
    gitignore = """# --- 凭据与运行时数据（绝对不入库）---
.env
.env.*
!.env.example
*.har
*.jsonl
last_login.json
redeem_net.json
profile_invite_net.json
trace_login.json
trace_native.json
ui_final_requests.json
us_batch_result.json
*.pem
*.key
*.p12

# --- 截图与抓包证据 ---
*.png
*.jpg
*.webp
*.mp4

# --- 反编译产物 / 工具链（体积巨大）---
out/
jadx/
jre17/
apk/
apk_out/
smali*/
*.apk
*.dex
*.jar

# --- Python ---
__pycache__/
*.py[cod]
.venv/
venv/
*.egg-info/
.pytest_cache/
.ruff_cache/

# --- 编辑器 / 系统 ---
.vscode/
.idea/
.DS_Store
Thumbs.db
"""
    with open(os.path.join(PUB, '.gitignore'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(gitignore)

    # 5) .env.example
    env_example = """# 邮箱服务（215 / YYDS Mail）—— 自行申请后填入
MAIL215_API_KEY=
MAIL215_BASE=https://maliapi.215.im

# 注册用默认值
MUSE_REGION=US
MUSE_DOB=1995-01-01
MUSE_FIRST=Kenji
MUSE_LAST=Sato
MUSE_CREATE_ACCOUNT=1

# 代理（Shifter 等），格式 http://user:pass@proxy.example.com:port
PROXY=
"""
    with open(os.path.join(PUB, '.env.example'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(env_example)

    # 6) README
    readme = """# aura-client-research

Muse（`muse.ai` / Android `com.facebook.aura`）**客户端协议研究**：注册链路、账号状态机、字段字典与实测记录。

本仓库只包含**协议结构、字段定义与实测结论**，不含任何凭据、会话或个人数据。

## 结构

```
src/     协议复现脚本（Python + Playwright）
docs/    逆向分析文档（按 00–26 编号排序）
data/    提取出的端点清单 / 字段结构
```

## 主要内容

- `docs/00-本次总结.md` —— 全部发现的汇总（先看这份）
- `docs/02-字段字典-APK.md` / `docs/03-字段字典-网页端.md` —— 两条通道的字段字典
- `docs/05-账号状态映射.md` —— `ActivationState` 17 态与四层状态机
- `docs/14-邀请码机制.md` —— 邀请码机制逆向
- `docs/17-索引.md` —— 文档目录与一分钟结论

## 核心结论

1. **网页端可纯协议建号**：`/api/auth/native/*` 五个端点即可完成注册，无需设备证明。
2. **激活（开户）在网页端不可完成**：`/api/hatch/*` 全量被 Meta checkpoint 拦截（邮箱码 → reCAPTCHA → 自拍人脸）。
3. **邀请码兑换可纯协议**：`POST /api/hatch/invite-code/redeem`（注意是连字符 `invite-code`）。
4. **账号状态唯一分水岭**：`send-otp` 响应的 `has_muse_account` 字段 —— `false` 为未开户，`true` 才可兑换。

## 配置

复制 `.env.example` 为 `.env` 并填写自己的凭据。`.env` 已被 `.gitignore` 排除。

## 免责声明

本项目仅用于**协议研究与互操作性分析**。请自行确保使用方式符合目标服务的条款与当地法律。
"""
    with open(os.path.join(PUB, 'README.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(readme)

    # 7) 统计
    total = sum(os.path.getsize(os.path.join(dp, fn))
                for dp, _, fns in os.walk(PUB) for fn in fns)
    print(f'生成完成: {PUB}')
    print(f"  src/  {stats['py']} 个脚本")
    print(f"  docs/ {stats['md']} 个文档")
    print(f"  data/ {stats['json']} 个数据文件")
    print(f'  总计  {total/1024:.0f} KB')


if __name__ == '__main__':
    main()
