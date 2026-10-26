# Changelog

## 5.5 — 2026-10-27 — StudyHub 平台托管交付

新增可选的平台托管能力，不改变纯离线用法；旧页面与旧检查规则照旧。

- `core/references/platform-delivery.md`：分层与“构建不清笔记”、bridge v1 四要素、笔记保存协议、部署拓扑红线、合约哈希、六步验收。
- `core/scripts/package_material.py`：页面资源 dry-run、ZIP 打包、`material-manifest.json` 生成（与服务器标题锚点注入规则一致）。
- `core/scripts/publish_material.py`：私有交互会话登录 → 上传 → 预检 → 显式发布 → 读回 entry/units；密码只从 `STUDYHUB_PASSWORD` 读取，TLS 始终校验，无跳过校验开关。
- `core/scripts/check_contract_sync.py`：核对内置 manifest schema 与 StudyHub 五个发布合约的固定 SHA256。
- `core/assets/material-manifest.schema.json` / `material-manifest.example.json`：导入清单契约与可校验示例。
- `core/scripts/check_page.js`：新增可选 `--platform` / `--manifest` 检查（重复显式锚点、运行时外链、清单唯一性/hash/路径穿越、页面与清单漂移）；默认行为不变。
- `core/scripts/test/test_platform_tools.py` + `fixtures/platform/`：打包回环、重复锚点、manifest hash 漂移三个离线测试。

### 5.5.1 — 2026-10-27

- `check_page.js --platform` 解析引号属性时不再被锚点/标签内的单引号截断（真实页面 `heading:切应力与剪切率：把'变形快慢'…` 曾误报重复/漂移）。
- manifest 漂移比对改用 id/标签兜底，未显式锚点的标题不再误报“清单锚点不在页面”。
- `publish_material.py` 拒绝非 loopback 的明文 `http://` 发布地址（避免公网明文密码），非法 scheme 直接退出。
- 测试补到 6 个：缺图、空/引号锚点、hash 漂移、重复锚点、非法发布地址。

### 维护入口

```powershell
python core/scripts/check_contract_sync.py --platform C:\Projects\StudyHub
node core/scripts/check_page.js page.html --platform --manifest manifest.json
python core/scripts/package_material.py page.html -o out.zip --manifest manifest.json --write
$env:STUDYHUB_PASSWORD='...'; python core/scripts/publish_material.py --zip out.zip --course-id <uuid> --title "..."
python -m unittest core/scripts/test/test_platform_tools.py -v
```

### 说明

- 5.4 的材料摄取（MinerU）改动是任务开始前工作区里已有的未提交工作，本版本提交不包含它；原工作保留在工作区。
- 本版本提交只含平台托管相关改动，未 push 到远端仓库。
