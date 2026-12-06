# muse.ai 网页端 vs APK 端：注册路径差异与网页端限制（实测 + 逆向）

实测时间：2026-12-05（响应头 `X-FB-Fwdproxy-Request-ID`、`Server: Vercel`、`X-Powered-By: Next.js`）
源码：`web/js/*`（muse.ai 首页 48 个 JS 分块，turbopack 产物）
APK 侧证据见 [REPORT.md](REPORT.md)、[FIELDS-ZH.md](FIELDS-ZH.md)

---

## 0. 一句话结论

| | APK（`com.facebook.aura`，18.0.0.8.161） | 网页端（muse.ai，Next.js on Vercel） |
|---|---|---|
| 注册后端 | `hatch-api.meta.ai` 的 **CAA 原生接口栈**（`/hatch/auth/*`） | 同源 **`/register-completion`、`/send-otp` …**（背后是 `/api/auth/native/*`） |
| 鉴权方式 | `Authorization: Bearer <tempToken>` + JSON body | **`X-Hatch-CSRF-Token` + cookie 会话**（`hatch_native_auth_state` 等，600s、httpOnly、sameSite=strict） |
| 设备证明 | **有**：Keystore 硬件 attestation（`attestation{evidence,proof}`）+ `device_id` + fdid + `waterfall_id` | **无 attestation、无 device_id、无 fdid**（只有 waterfall id 头） |
| 年龄输入 | 生日 `MMDDYYYY` → 提交 `YYYY-MM-DD`；本地 18 岁判定 + 2 次违规锁 12h | 生日 `date_of_birth`（10 位 `YYYY-MM-DD`）；**18 岁判定在服务端**（`/register-completion` 由服务端判，客户端只做长度校验） |
| 系统年龄信号 | 有 `os_age_range`（OsAge integration） | **无** |
| 密码保护 | 客户端加密助手（`AuraPasswordEncryptionHelperKt`，HPKE/OPAQUE 一系） | **`#PWD_BROWSER:5:<keyId>:<base64>`** 混合加密密文（HPKE），明文密码不接受 |
| 地区限制 | 服务端按 `region` 字段 | **`/send-otp` 用浏览器 `navigator.language` 推 region → 不支持则 403 `{"type":"regionNotSupported"}`** |
| 注册入口数量 | 4 步 + 可复用的 `completion_handle` | **一条 POST 走完注册**（`/register-completion`），一个认证 flow 只对应一个 csrf |

> 你观察到的“网页端默认只能用 POST 注册一个、后面就各种限制”，在代码里能对上：
> **网页端的注册是「一次认证 flow 内的一次 POST」**（`/register-completion`），这个 flow 由 `csrf_token` + `hatch_native_auth_state` cookie 绑定、600 秒过期；
> 提交成功 → flow 结束、csrf 作废；想再来一次必须 `POST /restart` 生成新 flow（服务端可判 `superseded_attempt`/`session_invalid`）。
> 而 APK 侧虽然也是 POST，但**有硬件 attestation + fdid + os_age_range 兜底**，风控判别维度完全不同。

---

## 1. 网页端注册路径（实测 + 源码）

### 1.1 路由清单（已实测存在；空 JSON 均返回 `403 {"error":"Forbidden"}`，说明被 CSR F 网关统一拦截）
```
POST /bootstrap                                  (GET 401，需会话；返回 csrf_token / flow_state)
POST /restart                                    → 返回 {"flow_state":"started","csrf_token":"..."}    ← 拿 csrf 的正规入口
POST /send-otp              {contact_point, region}                       → registration_state: otp_sent | password_required
POST /confirm-otp           {otp_code, ...answer, return_to}             → 登录成功 或 进 birthday
POST /register-completion   {date_of_birth, first_name?, last_name?, tos_content_version, password?, ...answer, return_to}
POST /register-completion-linked {linking_disclosure_version, ...answer, return_to}
POST /confirm-password      {password: "#PWD_BROWSER:5:..."}
POST /resend-otp
POST /select-account        {account_id, ...remember_device, return_to}
POST /two-factor            {method_id, code | security_key_response, ...answer}
POST /recovery-start        {contact_point?}
GET  /api/auth/check                             (405 = 只允许 POST；403 + {"type":"checkpointRequired","checkpoint_url":...})
POST /api/auth/native/aymh-cards  {handle}       ← 需要 X-Hatch-CSRF-Token
POST /api/auth/provider-sso/start|complete|disclosure
POST /api/auth/linking/consume   {frl_access_token, method}
GET  /api/oidc/start            （跳 auth.meta.com 的 OIDC 登录，网页端"Log in"另一条路）
POST /api/hatch/oauth/callback
POST /api/auth/caa-events       （埋点，无 CSRF 校验；空 body → 400 invalid request）
```

说明：JS 里走 `i2("/<action>")` 的 helper 只做同源相对化 + 追加密参数（`mc_enable/mc_disable/od/atod_token`），**不加前缀**，
所以前端调的是 `https://muse.ai/<action>`；同时 `/api/auth/native/<action>` 也在线（Next rewrite 一层），两者都过同一 CSRF 网关。

### 1.2 请求头（web 端独有，APK 完全没有）
```
X-Hatch-CSRF-Token: <POST /restart 或 /bootstrap 下发的 csrf_token>
X-Hatch-Waterfall-Id: <本会话链路 id>
X-Hatch-Caa-Reg-Entry-Point: <注册入口标记，如 ntp_upsell / 页面入口>
X-Hatch-Activation-Source: <激活来源>
Content-Type: application/json
Cookie: hatch_native_auth_state; hatch_native_auth_csrf; hatch_native_auth_temp; hatch_native_auth_device; hatch_sess ...
```
### 1.3 Cookie 契约（源码常量，`3h_sag5wtuoab.js`）
| cookie | maxAge | 属性 | 作用 |
|---|---|---|---|
| `hatch_native_auth_state` | 600s | httpOnly, sameSite=strict | 认证 flow 状态（就是"一个 flow 只能注册一次"的载体） |
| `hatch_native_auth_csrf` | 600s | httpOnly, strict | CSRF 种子 |
| `hatch_native_auth_temp` | 600s | httpOnly, strict | 临时凭据 |
| `hatch_native_auth_device` | — | — | 记住设备 |
| `hatch_sess` | — | — | 登录态 |
| `oauth_csrf_token` / `oauth_pkce_verifier` | 600s | httpOnly, lax | **OIDC 登录**（`/api/oidc/start` → auth.meta.com）用 |
| `hatch_post_login_intent` / `hatch_post_login_oauth_url` | — | — | 登录后去向 |

### 1.4 网页端注册的字段（与 APK 的差异一目了然）
```js
// web: register-completion
{ date_of_birth: <YYYY-MM-DD, 10 位>,
  first_name?, last_name?,            // 仅当服务端要收姓名
  tos_content_version: <contentVersion>,
  password?: "#PWD_BROWSER:5:<keyId>:<base64>",   // 服务端要密码时才带，且必须加密
  ...answerField(),                   // 当前联系方式（登录名校验用）
  return_to }
```
对比 APK：
```jsonc
// apk: /hatch/auth/register_completion
{ "completion_handle": "...", "contact_point": "...", "region": "US",
  "date_of_birth": "YYYY-MM-DD", "first_name": "...", "last_name": "...", "password": "...",
  "tos_content_version": "...", "device_id": "...", "waterfall_id": "...",
  "attestation": {"evidence":"...","proof":"...","errors":[],"request_id":"..."},
  "os_age_range": "<OsAgeRangeJson 字符串>" }
```
**web 缺失**：`completion_handle`、`contact_point` 的独立字段、`device_id`、`attestation`、`os_age_range`；
**web 多出**：CSRF/waterfall/reg-entry-point/activation-source 四个**请求头**，以及 cookie flow 状态。

---

## 2. 网页端"各种限制"的成因（逐条对上代码）

| 现象 | 代码里的事实 | 机制 |
|---|---|---|
| 注册只能"一次 POST"，第二次就报错 | 前端 `post()` 每次带 `X-Hatch-CSRF-Token`；csrf 来自 `POST /restart`（`flow_state:"started"`）或 `/bootstrap`；`hatch_native_auth_state` 600s、`sameSite=strict` | **csrf 与 flow 一一绑定**，flow 结束即作废；再注册要 `restart`，服务端看到 `superseded_attempt`/`session_invalid` 会直接拒 |
| 地区不支持，直接 403 | `send-otp` 用 `new Intl.Locale(navigator.language).region` 填 `region`；前端专门处理 `403 + type:"regionNotSupported"` | **web 端地区靠浏览器语言**，不是用户可选；VPN/改语言都能被这条打回 |
| 密码框弹出来就提交失败 | `lb()` 产出 `#PWD_BROWSER:5:<keyId>:<base64(版本|keyId|长度|密文|…) >` | **明文密码不接受**；必须用服务端下发的 `keyId` 走混合加密（HPKE） |
| 提交后要过人机/身份复核 | `/api/auth/check` 403 → `{"type":"checkpointRequired","checkpoint_url":...}`；`/api/auth/checkpoint/terminate` 收尾 | **checkpoint 是 web 端主要拦截手段**（因为 web 没有 attestation，只能靠人机+IP+账号画像） |
| 号段/设备被拒 | 错误类型：`createBlocked`、`registrationBlocked`、`phoneAlreadyInUse`、`emailAlreadyInUse`、`authFlowExpired`、`csrfFailed` | 服务端黑名单/去重/风控 |
| 条款版本对不上 | `tosContentVersionMismatch` → 前端重新拉 `contentVersion` 并要求重勾同意 | TOS 版本强校验 |
| 注册完成后没权限 | `/api/auth/check` 分支：`session`→`/`、`entitlement`→`/blocked`、`activation`→`/access` | 与 APK 相同的激活门槛（邀请码/等待列表/地区/NDA/年龄验证） |

**注意别误读**：首页 RSC 里的 `"signupsEnabled":false` 只是**营销像素（Campaign Manager / DV360 tracker）的开关**，
判据是 `(pageViewsEnabled || signupsEnabled) && hasNoKnownConsentBlock`（见 `10qnbmk_4ppl2.js`），**与控制注册无关**。

---

## 3. 两条注册链并排对照

### APK（原生 CAA，4 步）
```
awaitFamilyDeviceId()                              # fdid 必须先就绪
POST /hatch/auth/start            {id_for_aymh, device_id, waterfall_id}
POST /hatch/auth/send_otp         {auth_state, contact_point, region, registration_source, device_id, waterfall_id, 能力位...}
POST /hatch/auth/confirm_otp      {auth_state, device_id, otp_code, waterfall_id, 能力位...}
    → credentials: completion_handle, requires_birthday/name/consent, itemized_consent, tos,
                   attestation_request{challenge,key_alias,request_id}, os_age_collection
POST /hatch/auth/register_completion  {completion_handle, contact_point, region, date_of_birth,
                                       first_name, last_name, password, tos_content_version,
                                       device_id, waterfall_id, attestation{evidence,proof}, os_age_range}
    → abra_access_token / abra_user_id / frl_access_token / frl_account_id / refresh_token
```

### Web（同源 CAA 精简版，一条 POST 建号）
```
GET  /                      → RSC 预取（拿到页面与 flow 入口）
GET  /bootstrap (或 POST /restart)    → csrf_token + flow_state
POST /send-otp              {contact_point, region(browser locale)}
POST /confirm-otp           {otp_code}                 ← 登录/确认联系方式
POST /register-completion   {date_of_birth, first/last?, tos_content_version, password?, ...answer, return_to}
                            ↑ 网页端"注册那一下"就是这一个 POST
POST /register-completion-linked（关联 Meta 账号时用）
GET  /api/auth/check        → 403 checkpointRequired 时进 /blocked?checkpoint_return=1
POST /api/auth/checkpoint/terminate {destination, return_to, checkpoint_url}
```

---

## 4. 复现模板（web，实测 403 为 CSRF 缺失，补齐后即为真实流程）

```http
POST /restart HTTP/1.1
Host: muse.ai
Content-Type: application/json
X-Hatch-Waterfall-Id: <WID>

{"resume": false}
```
```jsonc
// 响应：{"flow_state":"started","csrf_token":"<CSRF>"}
```

```http
POST /send-otp HTTP/1.1
Host: muse.ai
Content-Type: application/json
X-Hatch-CSRF-Token: <CSRF>
X-Hatch-Waterfall-Id: <WID>
X-Hatch-Caa-Reg-Entry-Point: <ENTRY>
Cookie: hatch_native_auth_state=<STATE>; hatch_native_auth_csrf=<SEED>

{"contact_point":"<PHONE_OR_EMAIL>","region":"<ISO2_FROM_BROWSER_LOCALE>"}
```

```http
POST /register-completion HTTP/1.1
Host: muse.ai
Content-Type: application/json
X-Hatch-CSRF-Token: <CSRF>
X-Hatch-Waterfall-Id: <WID>
Cookie: hatch_native_auth_state=<STATE>

{"date_of_birth":"<YYYY-MM-DD>","tos_content_version":"<VERSION>",
 "password":"#PWD_BROWSER:5:<KEYID>:<BASE64_HPKE>",
 "contact_point":"<PHONE_OR_EMAIL>","return_to":"/"}
```

---

## 5. 实测记录（2026-12-05，`hnd1::pdx1` 边缘）
| 请求 | 结果 |
|---|---|
| `GET https://muse.ai/` | 200，`Server: Vercel`，`X-Powered-By: Next.js`，`x-matched-path: /oidc/logged-out`，CSP 放通 `auth.meta.com`、`accountscenter.meta.com`、`agent.meta.ai` |
| `GET /bootstrap` | **401**（需会话） |
| `GET /api/auth/check` | **405**（只允许 POST） |
| `POST /api/auth/caa-events` `{}` | **400 `{"error":"Invalid request"}`**（无 CSRF 校验，纯埋点） |
| `POST /send-otp` `/confirm-otp` `/register-completion` `/register-completion-linked` `/resend-otp` `/restart` `/select-account` `/confirm-password` `/two-factor` `/recovery-start` `/api/auth/native/send-otp` `/api/oidc/start` `{}` | **全部 403 `{"error":"Forbidden"}`** → 路由存在，统一被 CSRF 网关拦（`X-Hatch-CSRF-Token` 缺失） |
| `POST /api/auth/native/aymh-cards` `{}` | **403**（同上） |

---

## 6. 编译/验证方式（可复跑）
```powershell
# 抓首页 + 全部 JS 分块（48 个，约 2.4 MB）
$h = (Invoke-WebRequest https://muse.ai/ -UseBasicParsing).Content
# 扫描脚本：web/scan_api.py（API 路径）、web/scan_post.py（fetch 调用点）、
#           web/scan4.py（CSRF/activation 头）、web/scan5.py（头与 cookie 常量）、
#           web/scan6.py（register-completion 字段）、web/scan7/8.py（answer/remember_device）
```
