# aura-client-research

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
