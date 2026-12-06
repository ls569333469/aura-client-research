# muse.apk 注册限制 · 中文解读 + 字段字典

配套文件：[REPORT.md](REPORT.md)（英文技术版，含完整调用链与请求模板）
源码：`out/sources`（jadx 反编译产物）；字符串表：`strings_all.txt`

标注约定：
- **【实证】** 反编译代码/字符串里能直接读到的事实
- **【推断】** 依据命名惯例与上下文推出，样本内没有明文展开

---

## Part 1 · A 段「客户端硬限制」逐条中文解读

### A1 年龄 ≥ 18（客户端本地判，不看服务端脸色）
- **代码原话**：`MINIMUM_AGE_YEARS = 18`；`parseBirthday()` 用 `Period.between(birth, today).getYears() >= 18` 判断。
- **中文意思**：用户在"生日页"输入的日期，客户端先自己算年龄。**不满 18 岁：直接不提交，弹「账号未创建」**（`ACCOUNT_NOT_CREATED_DIALOG`）。输入格式必须是 `MMDDYYYY`（8 位数字，如 `03151995`），提交时转成 `YYYY-MM-DD`。
- **为什么重要**：这一步根本不发请求，服务端拦不到。
- **证据**：`NativeLoginBirthdayKt.java`、`NativeLoginViewModel.java:15346-15366`（生日本地解析 + UNDERAGE 分支）。

### A2 未成年尝试 2 次 → 本地锁 12 小时
- **代码原话**：`MAX_INVALID_AGE_ATTEMPTS = 2`；`INVALID_AGE_BLOCK_DURATION_MILLIS = 43200000`；`INVALID_AGE_CATEGORY = "InvalidBirthdayCountCategory"`。
- **中文意思**：失败计数存在 **`AuraMetaFRLSecureTokenStore`**（Meta 的 FRL 安全 token 存储，卸载重装/清数据未必清掉，因为它跟着 FRL 会话）。计数 ≥2 后 `isInvalidAgeBlocked()` 返回真，之后**所有创建账号入口（登录页、账号选择页 new-account、NTP upsell、OTP 后自动注册）统统被 `enforceAccountCreationAgeGate()` 直接掐死**，等 12 小时过期。
- **为什么重要**：反复试假生日会把自己锁死，不是每次都能重试。
- **证据**：`NativeLoginBirthdayKt.java:20-46`；门控点 `NativeLoginViewModel.java:16241-16247`，调用点 `8265 / 8429 / 8786 / 11296 / 11326 / 11354 / 13611 / 15330 / 15336 / 16513`。

### A3 OTP 必须先过，`completion_handle` 是入场券
- **代码原话**：`if (AdT.A0l(completionHandle) || contactPoint == null) → MISSING_COMPLETION_HANDLE → restartFromPhoneEntry(SESSION_EXPIRED_DIALOG)`。
- **中文意思**：注册的"身份证"是 `confirm_otp` 成功后服务端发的 **`completion_handle`（完成句柄）**。它是短时效的一次性票据；丢了/过期了就只能从手机号输入页重开，前面填的全作废。
- **证据**：`NativeLoginViewModel.java:7999-8005`。

### A4 要收哪些字段，由服务端「逐项开关」决定（不是固定表单）
- **代码原话**：`collectsSignupName = credentials.requiresName`；`collectsSignupBirthday = Companion.collectsBirthday(credentials)`；`collectsSignupPassword` 由 credentials 推导。
- **中文意思**：生日/姓名/密码这三格，**服务端说收才收**。`requires_birthday`（要生日）、`requires_name`（要姓名）、`requires_consent`（要同意条款）、`itemized_consent`（要分项逐条同意）、`os_age_collection`（要系统年龄区间）。服务端没要的字段客户端压根不显示、也不提交（提交时传 null）。
- **证据**：`NativeLoginViewModel.java:11305`、`16250-16257`、`8007-8044`。

### A5 密码是「服务端风控临时加的一道题」
- **代码原话**：`recoverIfPasswordRequired()`：当服务端返回 `InvalidRequest`，日志打 `"register_completion requires a password; showing the field"`，然后弹密码框 + `PASSWORD_REQUIRED_DIALOG`。
- **中文意思**：默认流程可能不收密码（走 OTP + passkey）；一旦服务端判"这次得设个密码"，客户端会**把已提交的注册拦回来、补一次密码输入**。也就是说：**同一套接口，不同账号/不同风险等级填的字段不一样**，别写死请求体。
- **证据**：`NativeLoginViewModel.java:13274-13296`；错误常量 `HatchCaaErrorType.CREDENTIALS_UNAVAILABLE / INCOMPLETE_CREDENTIALS`。

### A6 TOS 版本必须对得上 + 分项同意逐条勾
- **代码原话**：`tos_content_version` 取自 `credentials.tos`（`withCompletionTos(...)`）；服务端错误码 `tosContentVersionMismatch` 专门管这个。
- **中文意思**：条款是"带版本号"的。客户端提交时必须带上**当前版本号**，版本不对直接被拒（说明条款更新了，要重新拉 `/hatch/tos_status`）。另有 `itemized_consent`（分项同意）——不是一个总勾选框，而是**每条都要单独勾**，全勾完才允许进提交（`onBirthdayContinueClicked` 里初始化每项 false，勾满后 `NavigateToItemizedConsent`）。
- **证据**：`HatchReTosRepository.java:73`（`/hatch/accept_tos`）、`StefiHatchPath`（`/hatch/tos_status`）、`NativeLoginViewModel.java:11305,15383-15404`。

### A7 硬件密钥证明（attestation）——挡批量注册的主闸
- **代码原话**：服务端下发 `attestation_request{challenge, key_alias, request_id}`；客户端用 Android Keystore 别名 `HATCH_REGISTRATION_KEY_ALIAS = "w6CmevIyM/PL6Q5uUDw="` 生成证明，产出 `attestation{evidence, proof, errors, request_id}`；失败码 `KEY_ROTATION_FAILED`（密钥轮换失败）/`PROOF_FAILED`（证明生成失败）；超时预算 `OPERATION_TIMEOUT_MILLIS=10000`、`SUBMIT_BUDGET_MILLIS=3000`。
- **中文意思**：注册时要在**设备的安全芯片（TEE/Keystore）里**，用服务端给的随机挑战值签一份"这台设备是真的、密钥是硬件保护的"证明。**模拟器 / 改包 / 批量脚本基本拿不到这个 proof**，只能拿到 `KEY_ROTATION_FAILED` 或 `PROOF_FAILED`，然后被服务端或本地判失败。
- **补充**：还有密钥轮换逻辑（`rotationFor` / `restartRotation`），说明同一设备注册多次会被要求换钥。
- **证据**：`HatchRegistrationAttestor.java:262-372`、`HatchRegistrationAttestorKt.java`、`AuthRegistrationAttestationJson.java`。

### A8 设备指纹三元组：`device_id` + fdid + `waterfall_id`
- **代码原话**：所有认证请求先 `AuraFamilyDeviceId.awaitFamilyDeviceId()` 再发（`postWithFamilyDeviceId`）；请求体里带 `device_id` 与 `waterfall_id`。
- **中文意思**：
  - `device_id`（`HatchAttestationDeviceId`）= 这台设备在 Meta 体系里的设备标识（带证明版本）；
  - **fdid = Family Device ID（家族设备 ID）**，Meta 全家族 app 共用的设备主键，**必须先拿到才允许发认证请求**；
  - `waterfall_id` = 这次注册流程的**链路/漏斗 ID**，用来把同一轮注册的所有请求串起来做风控与归因。
- **为什么重要**：换 IP、换手机号但设备主键不变，服务端一眼看出是同一台设备在批量注册。
- **证据**：`HatchAuthApi.java:80-107`、`AuthRegisterCompletionRequestJson.java`、`AuthStartRequestJson.java`。

### A9 系统年龄区间（OS age range）
- **代码原话**：`credentials.osAgeCollectionRequested` 为真时，`NativeLoginViewModel.osAgeRange(completionHandle, activity)` 调 `OsAge` integration 取系统年龄信号，把结果作为 `os_age_range` 提交。
- **中文意思**：除了用户自己填的生日，**客户端还会去问操作系统/应用商店要"这个账号的年龄段"**（`OsAgeRangeJson`：`age_lower` 下限、`age_upper` 上限、`age_range_type` 区间类型、`source` 来源、`significant_change_status` 是否发生过年龄状态重大变更、`most_recent_approval_date` 最近确认时间）。**自己填 18+ 但系统年龄段显示未成年 → 对不上会触发二次年龄验证（CCV / 证件 / 信用卡）。**
- **证据**：`OsAgeRangeJson.java`、`OsAgeCollector.java`、`NativeLoginViewModel.java:12454-12479`、`:11288-11295`。

### A10 风控限流分类（客户端上报口径）
- `HatchCaaRateLimit`：`PLATFORM_BUDGET`（平台级配额/预算性拦截）、`ATTEMPT_BLOCK`（尝试次数超限封堵）。
- **中文意思**：失败了客户端要按"是配额用完了"还是"你试太多次了"分别上报，服务端据此升级到 checkpoint / 冷却期。
- **证据**：`HatchCaaRateLimit.java`、`HatchCaaFailureClassificationKt.java:114-118`。

---

## Part 2 · 字段字典（抓包/日志对照手册）

### 2.1 注册主链路 · 请求字段

| 字段 | 中文含义 | 谁产生 | 取值 / 说明 |
|---|---|---|---|
| `id_for_aymh` | **AYMH 预填标识**（Accounts You May Know，"你可能认识的账号"）【推断自 `HatchCaaEventFlow.AYMH*`】 | 客户端/服务端 | 用于登录页预填熟人账号；注册链路可为 null |
| `device_id` | 设备标识（带*证明性*的 device id） | 客户端 | `HatchAttestationDeviceId.INSTANCE.get()` |
| `waterfall_id` | 本轮流程链路/漏斗 ID | 客户端 | `HatchAuthFlowContext.snapshot().waterfallId` |
| `auth_state` | 认证会话状态令牌 | 服务端（上一步返回） | 串起 start→send_otp→confirm_otp |
| `contact_point` | **联系方式**（手机号或邮箱） | 用户输入 | 注册主键，最终账号的登录标识 |
| `region` | 地区（ISO-2 国家码）【实证：`selectedCountry.iso`】 | 用户选/系统推 | 影响可用条款、年龄规则、地区封锁判定 |
| `registration_source` | 注册入口来源 | 客户端 | 埋点/归因用（哪个页面/哪个渠道进来的） |
| `otp_code` | 短信/邮件验证码 | 用户输入 | 错误 → `invalidCode` |
| `password` | 密码 | 用户输入 | **服务端按风控决定是否必填**（见 A5） |
| `date_of_birth` | 生日 | 用户输入 | 客户端内部 `MMDDYYYY` → 上送 `YYYY-MM-DD` |
| `first_name` / `last_name` | 名 / 姓 | 用户输入 | 仅当 `requires_name` 为真才收集；`collectsSignupName` 控制 |
| `tos_content_version` | **条款内容版本号** | 服务端 `credentials.tos` | 版本不符 → `tosContentVersionMismatch` |
| `attestation` | 硬件密钥证明包 | 客户端 Keystore | 含 `evidence`（证书链/证据）、`proof`（签名证明）、`errors[]`、`request_id` |
| `os_age_range` | 系统年龄段 | OS/商店（`OsAge`） | JSON 字符串：`age_lower`/`age_upper`/`age_range_type`/`source`/`significant_change_status`/`most_recent_approval_date` |
| `completion_handle` | **注册完成句柄**（一次性票据） | 服务端（`confirm_otp` 后） | 缺失/过期 → `completionHandleInvalid`、`MISSING_COMPLETION_HANDLE` |
| `silent_auth_capability.use_cases[]` | 静默认证能力清单 | 客户端 | 声明本机支持哪些免交互认证方式 |
| `supported_landing_presentations[]` | 支持的落地页样式 | 客户端 | 让服务端下发兼容的 UI 变体 |
| `supports_meta_two_factor` | 是否支持 Meta 家族 2FA | 客户端 | 影响 2FA 走本 app 还是跳家族 app |
| `supports_ntp_upsell_account_choice` | 是否支持"新用户要不要同时开别的 Meta 账号"的选择 | 客户端 | NTP=New To Platform，见术语表 |

### 2.2 注册上下文 · 服务端返回（`AuthCredentialsJson` / `HatchAuthCredentials`）

| 字段 | 中文含义 | 对注册流程的影响 |
|---|---|---|
| `registration_state` | **注册状态机**：`pending_contact_point` → `confirm_contact_point` → `name_completion` → `linking_disclosure_required` → `confirmed` | 决定下一步进哪个页面 |
| `completion_handle` | 完成句柄（见上） | 没有它就不能提交注册 |
| `requires_birthday` | 是否要收集生日 | 真 → 进生日页（18 岁门控在这一页） |
| `requires_name` | 是否要收集姓名 | 真 → 姓名格出现 |
| `requires_consent` | 是否要总同意 | 真 → 弹同意页 |
| `itemized_consent` | **分项同意清单**（每条独立勾选） | 有 → 先逐条勾完才能提交 |
| `tos` | 条款内容 + 版本号 | 提供 `tos_content_version` |
| `attestation_request` | 证明请求 `{challenge, key_alias, request_id}` | 有 → 必须先算 attestation 才能提交 |
| `os_age_collection` | 是否要求系统年龄区间 | 真 → 调 `OsAge` 并把 `os_age_range` 带上 |
| `disclosure_presentation` | 披露页文案变体 | 关联账号前要展示的"账号关联披露" |
| `ntp_upsell` / `ntp_upsell_choice` / `ntp_upsell_pending` | 新用户挽留/多账号开通推荐 | NTP=New To Platform：注册成功后是否顺带开其它 Meta app 账号 |
| `login_contact_point` | 已有账号的登录联系方式 | 用于"这个号已有 Muse 账号"分支 |
| `account_selection_challenge` | 选账号挑战 | 多账号时的选择器 |
| `two_factor_challenge` | 2FA 挑战 | 需 TOTP/短信/安全密钥 |
| `checkpoint_challenge` | **风控 checkpoint（人机/身份复核）** | `checkpointRequired`：要过验证页才能继续 |
| `reactivation_challenge` | 账号被停用需重新激活 | `reactivation_required` |
| `abra_access_token` / `abra_user_id` | Meta 账号体系（ABRA）的访问令牌 / 用户 ID | 注册成功的产物 |
| `frl_access_token` / `frl_account_id` | FRL 家族账号体系令牌 / 账号 ID【推断：FRL = Family/家族账号体系】 | 注册成功的产物 |
| `refresh_token` | 刷新令牌 | 换取后续 access token |
| `linking_failed` / `linkFailed` | 账号关联失败 | 关联 Meta 账号时失败分支 |
| `notice_title` / `notice_body` | 提示标题/正文 | 服务端下发文案（如"账号未创建"） |

### 2.3 服务端错误码 · 注册被拒的真实原因（`HatchAuthErrorKt`）

| 错误码 | 中文含义 |
|---|---|
| `underage` / `underageRegistration` | 未成年 / 未成年注册被拒（服务端侧再判一次） |
| `registrationDisabled` | 注册功能被关 |
| `registrationBlocked` / `createBlocked` | 该账号/设备/地区被禁止创建 |
| `phoneAlreadyInUse` / `emailAlreadyInUse` | 手机号/邮箱已注册 |
| `tosContentVersionMismatch` | 条款版本不一致（要重新拉 `/hatch/tos_status`） |
| `completionHandleInvalid` | 完成句柄无效/过期 |
| `invalidPassword` | 密码不合规 |
| `invalidRequest` | 请求不合法（**常意味着"你少填了服务端这次想要的字段"，如密码**） |
| `checkpointRequired` | 需要过风控 checkpoint |
| `additionalVerificationRequired` | 需要额外验证（证件/信用卡/人脸等） |
| `registrationRecoveryRequired` | 需走注册恢复流程（防占号/异常中断） |
| `accountCreatedWithoutSession` | 账号已建但没拿到会话（半成功状态，要补登录） |
| `invalidCode` | 验证码错 |
| `pendingConfirmation` | 该联系方式有待确认的流程（前任流程没走完） |
| `contactPointRequiresPasswordLogin` | 该联系方式只能用密码登录（不能OTP） |
| `contactPointIsTwoFactorMethod` | 该联系方式是别人的 2FA 手段（不能拿来注册） |
| `methodDoesNotSupportSend` | 该验证方式不支持发送 |
| `invalidSelection` | 选择项非法（选账号/选项越界） |
| `passkeyAuthenticationFailed` / `securityKeyUnavailable` | passkey/安全密钥不可用或失败 |
| `linkFailed` / `linkHandleInvalid` / `noLinkedAccount` / `invalidSsoToken` | 关联 Meta 账号失败类 |
| `invalidTwoFactorState` | 2FA 状态非法 |

### 2.4 客户端错误码（`HatchCaaErrorType`）· 本地判失败的原因

| 客户端错误 | 中文含义 |
|---|---|
| `invalid_birthday_input` | 生日输入非法（格式/日期） |
| `missing_completion_handle` | 缺完成句柄 |
| `credentials_unavailable` / `incomplete_credentials` | 凭据丢失/不完整（会话过期） |
| `name_required` | 服务端要姓名但没给 |
| `checkpointRequired` | 需 checkpoint |
| `reactivation_required` | 需重新激活 |
| `linking_disclosure_required` / `unavailable` | 需展示/无法展示关联披露 |
| `linking_failed` | 关联失败 |
| `temp_token_unavailable` | 临时令牌拿不到 |
| `transport_failure` / `malformed_response` / `untyped_api_error` | 网络/解析/未知错误 |
| `session_expired` / `superseded_attempt` / `already_loading` | 会话过期 / 被新尝试顶掉 / 正在加载 |
| `ntp_upsell` | 需要处理 NTP 推荐流程 |
| `one_tap_unavailable` / `selector_unpresentable` | 一键登录不可用 / 选择器无法展示 |
| `security_key_options_limit` | 安全密钥选项数量超限 |
| `zari_not_matched` | ZARI 交换不匹配【推断：ZARI 为内部账号链接渠道】 |
| `write_failed` | 本地写入失败 |

### 2.5 激活门槛字段（`/hatch/activation_statuses`）· 注册之后还有几道门

| 字段 | 中文含义 | 卡点类型 |
|---|---|---|
| `has_completed_hatch_activation` | 是否完成产品激活 | 功能门 |
| `has_hatch_access` | 是否被授予访问资格 | 灰度/白名单 |
| `has_provisioned_vm` | 是否已分配保密 VM | 资源门 |
| `vm_lease_attestation_requested` | VM 租用是否要求证明 | 设备门 |
| `invite_code_entry_available` | 是否开放邀请码入口 | **邀请码门** |
| `has_redeemed_invite_code` | 是否已兑换邀请码 | 邀请码门 |
| `enter_invite_code_screen` | 邀请码输入页文案 | UI |
| `waitlist_available` / `waitlist_status` / `waitlisted_screen` | 等待列表是否开放 / 当前状态（如排队中） | **排队门** |
| `is_in_geoblocked_region` | 是否处于地区封锁区 | **地区门** |
| `is_nda_required` | 是否需签 NDA | 合规门 |
| `age_verification_layout` / `age_verification_methods[]` / `ccv_status` | 年龄二次验证页 / 可用方式 / 信用卡验证状态 | **年龄验证门** |
| `is_vm_type_selection_required` / `is_vm_type_plan_required` | 是否要选 VM 机型/套餐 | 计费门 |
| `has_cleared_acquisition` | 渠道获取是否已清关 | 渠道门 |
| `requires_name` / `name_prefill` / `name_dialog` | 姓名补全 | 资料门 |
| `retos` | **Re-TOS**（条款重新确认） | 合规门 |
| `email_address_prefill` | 邮箱预填 | UI |

### 2.6 内部代号术语表（读日志/抓包时最容易看懵的缩写）

| 代号 | 展开 / 含义 | 依据 |
|---|---|---|
| **CAA** | Create Account API（注册接口族，`/hatch/auth/*`），配套 `HatchCaaStage` 阶段枚举 | `HatchCaaStage.java` |
| **hatch** | 本 app 的产品代号（Muse 的客户端侧命名） | `StefiHatchPath`、settings 里 "Muse" |
| **NTP** | **New To Platform**（平台新用户），`HatchCaaEventFlow.NEW_TO_PLATFORM = "ntp"` | `HatchCaaEventFlow.java` |
| **NTM** | **New To Meta**（Meta 新用户），`NEW_TO_META = "ntm"` | 同上 |
| **AYMH** | Accounts You May Know（"你可能认识的账号"），变体 `aymh_fb/ig/frl/wa` | `HatchCaaEventFlow.java` |
| **FRL** | Meta 家族账号/会话体系（`frl_access_token`、`AuraMetaFRLSecureTokenStore`）【推断：Family/家族链路】 | 字段与类名 |
| **ABRA** | Meta 账号 token 体系（`abra_access_token`、`AuraSessionManager.refreshAbraToken`） | `AuraSessionManager` |
| **CVM** | **Confidential VM**（保密虚拟机），每账号的隔离环境 | `ConfidentialVmRepository` |
| **VM lease / notary** | VM 租用 + 公证 token（`X-Hatch-Notary-Authorization`） | `HatchNotaryTokenCacheKt:12` |
| **DBL** | **Device Based Login**（基于设备登录），`/hatch/auth/dbl_login`、`dbl_provision` | 字符串 `fb4a_dbl_*` |
| **ZARI** | 内部账号链接/交换通道，`/hatch/auth/zari_exchange`【推断】 | `AuthZariExchangeRequestJson` |
| **SSO exchange** | 用 Google/家族 app 账号换本 app 会话，`/hatch/auth/sso_exchange` | `AuthSsoExchangeRequestJson` |
| **CCV** | **信用卡验证年龄**（卡号录入 + 3DS 挑战：`HatchCcvCardEntryHost`、`HatchCcvThreeDSChallengeDialog`、`CCV_FORM`） | 字符串 + `ageverification/ccv` 包 |
| **RETOS** | Re-TOS：条款更新后重新确认 | `HatchReTosRepository` |
| **waterfall_id** | 流程链路/漏斗 ID（把一轮注册的所有请求串起来做风控归因）【推断：漏斗/实验瀑布流】 | `HatchAuthFlowContext.snapshot()` |
| **fdid** | **Family Device ID**（Meta 全家族共用设备主键） | `AuraFamilyDeviceId` |
| **itemized consent** | 分项同意（一条一条勾，不是一个总框） | `NativeLoginItemizedConsent` |
| **upsell** | 挽留/加推（注册成功页推"再开个别的 Meta 账号"） | `HatchNtpUpsellOffer` |
| **disclosure presentation** | 关联披露页（把 Meta 账号关联到本 app 前的告知） | `disclosure_presentation` |

---

## Part 3 · 怎么用这份字典（实操对照）

**① 抓包时按顺序比对**：`start`（拿 temp token）→ `send_otp`（`registration_source`/`region` 对不对）→ `confirm_otp`（看返回里的 5 个开关：`requires_birthday/requires_name/requires_consent/itemized_consent/os_age_collection` + 有没有 `attestation_request`）→ `register_completion`（字段是否与服务端要的一致）。

**② 报错定位口诀**：
- `invalidRequest` + 本地"requires a password"日志 → **这次必须带 `password`**（A5）
- `tosContentVersionMismatch` → 先去 `GET /hatch/tos_status` 取最新版本（A6）
- `checkpointRequired` / `additionalVerificationRequired` → 不是字段问题，是**要过人机/身份验证**（B 段服务端面）
- `underage` / `invalid_birthday_input` / 弹"账号未创建" → **生日判定**（A1）；连续触发 → **12 小时锁**（A2）
- `completionHandleInvalid` / `missing_completion_handle` → 句柄过期，**从 `send_otp` 重来**（A3）
- `KEY_ROTATION_FAILED` / `PROOF_FAILED` → **设备证明没过**（A7），改包/模拟器场景基本死在这
- 注册成功后功能还是进不去 → 去看 `/hatch/activation_statuses` 的 **邀请码/等待列表/地区/NDA/年龄验证**（2.5）

**③ 改包/脚本刷注册会撞哪几条（按命中概率排序）**：
1. A7 硬件密钥证明（最难绕，TEE 内密钥 + 服务端 challenge）
2. A2 + A1 年龄门（本地硬判 + 12 小时锁）
3. A8 设备指纹三元组（`device_id` + fdid + `waterfall_id` 关联）
4. A4/A5 服务端字段开关（请求体写死就 `invalidRequest`）
5. A6 TOS 版本 + 分项同意
6. A9 OS 年龄区间与自填生日不一致 → 二次年龄验证（`CCV`/证件）
7. B 段 `createBlocked / registrationBlocked / phoneAlreadyInUse`（号源与设备信誉）
8. 激活层邀请码 / 等待列表 / 地区封锁（注册成功也白搭）
