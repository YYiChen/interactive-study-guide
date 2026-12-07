# 平台托管交付（StudyHub）— 可选

适用：只有任务明确要求把已生成的学习页交付到 StudyHub 时才读本文件。默认交付仍是**本地 HTML**，不联网、不上传。

本文件只写上传端真正依赖的**材料发布契约**、工具用法与数据边界：不记录平台的实时部署状态，也不复制平台内部实现。平台真相在自己的仓库：`contracts/`（发布契约）、`docs/`（当前 release 交接、验收与 runbook）。

## 1. 职责边界

- 本 skill：AI 一级整理、生成有效学习 HTML；用户明确要求时才按规则打包、预检、发布。用户没要求上传时只生成本地页面。
- 平台：上传后的 HTML 处理与 bridge 注入、笔记/Annotation、手写、同步、导出、平板/APK、服务部署与运维。
- 只上传学习材料：**不读取、不覆盖个人 Note/Annotation**；发布新材料版本不清个人数据，旧版本出处仍可核查。
- 账号、域名、部署路径、base URL、课程/材料 ID 等可变配置由任务环境或用户私有配置提供，不写进 skill、HTML 或命令输出。

## 2. 发布契约（上传端依赖的最小集合）

- material manifest v1：`core/assets/material-manifest.schema.json` 给出字段与常量（`manifestVersion=1`、`course{id,code,title}`、`material{id,title,kind,entrypoint,...}`、`units[]`、`files[]{path,sha256,bytes,mime,role}`、`trustMode`）。打包脚本生成的 manifest 必须能满足平台 `contracts/material-manifest.schema.json`。
- HTTP（相对平台 `/api/v1`，以平台 `contracts/openapi.yaml` 为声明源）：
  - `GET /session` 取 CSRF token，`POST /session/login` 私有会话登录；
  - `POST /imports`（multipart：`file` + `courseId`/`materialId`/`title`，`Idempotency-Key` 必填）→ 预检 job；
  - `GET /imports/{id}` 轮询 `state`（`ready` / `blocked` / `failed` / `published`）与 `report.errors`；
  - `POST /imports/{id}/publish`（`{trustMode}`，`Idempotency-Key` 必填）→ material/version；
  - `GET /materials/{id}`、`GET /materials/{id}/versions`、`GET /materials/{id}/versions/{versionId}/manifest`、`GET /materials/{id}/versions/{versionId}/units` 读回材料、清单与 unit map；
  - `GET /content/{materialId}/{versionId}/<path>` 读回派生页面与资源（平台运行时提供；openapi 未见声明，由发布脚本运行时校验，不在静态兼容检查内）。
- 兼容性以 `check_contract_sync.py` 的兼容检查为准，**不钉固定 SHA256**；平台内部契约测试留在平台。

## 3. 工具用法

```powershell
# 1) 兼容性检查（不给 --platform 时只校验本 skill 内置 schema/示例）
python core/scripts/check_contract_sync.py
python core/scripts/check_contract_sync.py --platform <StudyHub 平台仓库根目录>

# 2) 打包：默认 dry-run；只有 --write 才写 ZIP，不自动上传
python core/scripts/package_material.py site/index.html
python core/scripts/package_material.py site/index.html --write out.zip --manifest manifest.json --material-id <现有或新建材料 UUID> --course-code DEMO101 --course-title "Demo" --material-title "Demo guide"

# 3) 静态检查（页面 + manifest）
node core/scripts/check_page.js site/index.html --platform --manifest manifest.json

# 4) 显式发布：先预检，确认后发布并读回
python core/scripts/publish_material.py --base <平台 API URL> --reader-base <平台 Web UI base> --zip out.zip --course-id <uuid> --material-id <uuid> --title "Demo guide" --username <账号> --credentials <私有 JSON> --report publish.json

# 只预检、不发布（验证缺资源/错误 hash/版本等被平台拒绝）
python core/scripts/publish_material.py --base <平台 URL> --zip out.zip --course-id <uuid> --material-id <uuid> --title "Demo guide" --username <账号> --preflight-only
```

- 目标必须显式：`--material-id`（修订已有材料，或调用方选定的新 UUID）或 `--new-material`（脚本按包内容派生一个确定性 UUID 并打印，之后更新复用同一 ID）；两者都不给时脚本直接拒绝，避免目标不明的新建。
- 新建/修订：同一 `materialId` + 新包 = 新版本；发布后脚本校验旧版本仍可读回，并打印可访问 URL。
- 可访问链接必须验证：脚本用已登录会话 GET reader URL，要求 HTTP 200 + `text/html` + SPA 根节点；`--reader-base` 用于 API 主机与 Web UI 不同源时（API 单独跑在 loopback 时只访问 API 不能证明阅读器可打开）。报告里 `readerUrlVerified=false` 表示链接未验证，**不得声称平台可读**。
- `--preflight-only` 只上传并等预检结果，不发布；预检 `blocked` 时打印平台报告的错误。
- 认证：密码从环境变量或 `--credentials` 私有 JSON 读取，不写入 skill、HTML 或输出；HTTPS 始终校验证书。非 loopback 明文 HTTP 默认拒绝，只有用户明确授权该端点时才可 `--allow-plaintext`（该链路不加密，不得称为安全连接）。
- 幂等：上传/发布的 `Idempotency-Key` 由包内容与显式目标派生，同一命令重试重放同一 job/version；需要真正的新请求时显式 `--idempotency-key`。
- 旧页面（没有 manifest）：不写 `--manifest` 打包，上传时显式给 `courseId`/`materialId`/`title`；平台按入口页回退生成 manifest（kind 依据 adapter 推断），发布流程相同。
- 读回：派生 entry（bridge 标记）、version manifest、每个非 HTML 资源的 HTTP 状态与 sha256、units 唯一性、旧版本可访问、reader 链接可打开；结果打印并写入 `--report`。任一步失败即视为交付未完成。

## 4. 数据与信任边界

- 发布不改笔记/Annotation；HTML 重建只替换派生页面。
- 上传 HTML 是“可信交互”而非沙箱：bridge 由平台注入，未知脚本按平台规则隔离；`trustMode` 由发布者显式选择（默认 `trusted-interactive`，不确定时用 `quarantined-preview`）。
- 本 skill 不实现 bridge、笔记协议、手写/平板或服务器运维；这些以平台文档为准，需要时只引用，不在教学规则里追踪内部变化。

## 5. 平台文档（引用，不复制）

- `contracts/material-manifest.schema.json`、`contracts/openapi.yaml`：发布契约。
- `contracts/bridge-v1.md`、`contracts/bridge-message.schema.json`：bridge 注入与页面锚点（生成页面只需 `data-isg-anchor` 语义，不实现 bridge）。
- `docs/handoff-*.md`：当前 release 与线上状态（实时事实以平台最新交接为准，skill 不保存部署状态）。
- `docs/runbook.md`、`docs/ownership.md`：部署/备份/归属（只供了解，skill 不执行服务器操作）。
