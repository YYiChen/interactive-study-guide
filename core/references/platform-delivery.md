# 平台托管交付（StudyHub）

适用：把本 skill 生成的课程页面从「单文件本地阅读」升级为「服务器托管 + 外挂笔记」。
本文只规定**交接边界与验收口径**，不复制平台源码；平台实现真相在 StudyHub 仓库。

## 1. 分层与不可逆边界

- 课程材料：`raw/` 原件只读；页面只改源片段/构建脚本，**不手改构建产物 HTML**。
- 平台：`C:\Projects\StudyHub`（React/TS/Vite 前端，Django 5.2 + Waitress 后端，SQLite）。
- 发布：构建 `web/dist` → 打包 release zip → 远端 `C:\StudyHub\releases/<id>` → `activate-release.ps1` 切换 `current`。
- **笔记数据在数据库与私有上传目录，不随材料构建或发布清空。** 迁移只做加法；改 schema 必须带迁移并演练回滚。

## 2. 合约版本（兼容性基线）

| 文件 | SHA256 |
| --- | --- |
| `contracts/bridge-v1.md` | `b66d650fc0e3dbc54b81d1b5732630ce9ad0f3f5621ccd1ab47e71451ed97c4d` |
| `contracts/bridge-message.schema.json` | `5c715da7f8a6a6c208987704c3afbb582b0ef00bb3a0f1628732b66155e1e702` |
| `contracts/material-manifest.schema.json` | `8dcf5c4fd37acf513dfeb02996cad7060953e6c75254e9f9f1a505fc22e8cd58` |
| `contracts/note-document.schema.json` | `3ce4302be4e34af8a20ea4764288c136b3a628ddd6a1796242582a6460850540` |
| `contracts/openapi.yaml` | `9c8ae5950508be0f9823471e4a31a574843153208542a3a8ea655def3b23316c` |

改动任一合约必须同步升级版本号并在 StudyHub `docs/` 记录；页面侧不猜测未声明的字段。

## 3. 页面接入（bridge v1）

- 课程页通过 iframe 载入，页面只依赖 `window.ISG_BRIDGE` 注入的小型 bridge，不直连平台 API。
- bridge 四要素校验：`source`、`origin`、`frameSessionId`、`bridgeVersion`；缺一即拒收。
- 批注单元以标题为锚：`data-isg-anchor`（可选，缺省由平台按标题文字派生）；不要用重复的 `data-isg-anchor`。`data-isg-unit` 在正文里是内容类别标记，不要拿它当全局唯一 ID。
- 右键菜单、荧光笔使用 CSS Custom Highlight API；文本选择需带单元定位，图片/公式拖拽需有稳定锚点。
- 离线：页面与字体、MathJax 均本地化，不得依赖 CDN；笔记草稿存 IndexedDB，重连后按 If-Match 重试。

## 3.1 打包与检查工具

```bash
# 只报告：文件、缺口、外链、标题单元，不写包
python core/scripts/package_material.py site/index.html

# 写包；需要平台导入清单时同时生成 manifest
python core/scripts/package_material.py site/index.html --write out.zip \
  --manifest manifest.json --course-code DEMO101 --course-title "Demo" \
  --material-title "Demo guide" --material-id <现有材料 UUID>

# 平台模式静态检查（可选；旧页不加参数时行为不变）
node core/scripts/check_page.js site/index.html --platform
node core/scripts/check_page.js site/index.html --platform --manifest manifest.json

# 平台合约与 skill 内置副本是否漂移
python core/scripts/check_contract_sync.py --platform C:/Projects/StudyHub

# 显式发布（密码只放环境变量；TLS 始终校验，无跳过开关）
python core/scripts/publish_material.py --zip out.zip \
  --course-id <uuid> --title "Demo guide" --username owner --report publish.json
```

打包脚本默认 dry-run；只有显式 `--write` 才生成 ZIP，不自动上传。静态检查只能证明锚点/清单结构，不能证明 bridge 在同一浏览器会话里真的握手成功；后者必须跑真实页面。

## 4. 保存协议

- 服务端以 `ETag: "note-<id>-r<revision>"` 做乐观锁；客户端保存带 `If-Match`。
- `428` = 缺少前置条件；`412` = 版本冲突，弹冲突条并提供「另存分支 / 查看差异」，不得静默覆盖。
- 重试必须复用同一 `Idempotency-Key`；服务端按 key 重放结果。正文与标题分开保存，切换笔记时取消上一笔记的防抖任务。
- 服务端从正文派生 `plain_text` 供搜索；笔记正文是权威数据，导出 Markdown/PDF 从服务端版本生成。

## 5. 部署拓扑与红线

- Waitress 只监听 `127.0.0.1:54983`；Caddy 只监听 `127.0.0.1:54883`（配置必须有 `bind 127.0.0.1`）。
- 不接管现有 80/443，不改 sshd、不改其他服务 owner、不抢既有端口。
- **禁止用忽略 TLS 错误或明文密码公网登录来冒充上线。** 公网 HTTPS 需要域名/DNS/证书授权，缺失时保持回环部署并把阻塞写清楚。
- Windows 计划任务用 SYSTEM + BootTrigger，`StopOnIdleEnd=false`，`RestartCount=999`；安全软件可能整树杀进程，出现「任务 Ready 但无监听」先查外部杀软。
- 远端只经 `ssh -tt guha` 交互通道；传文件用 base64 分块 + SHA256 校验，不依赖开发机常驻的 Vite/Node/FRP。

## 6. 每次平台交付的最小验收

1. 构建并在 clean tree 打 release；记录 release id、zip SHA256、`gitCommit`。
2. 安装/激活后检查：`/api/v1/health/live`、`/ready`、仅回环监听、当前 release 指针。
3. API 验收：登录、课程/材料、笔记 CRUD、ETag 412、幂等重放、来源、导出、越权隔离、登出。
4. UI 验收：登录跳转、课程页 iframe、bridge 握手、选中/荧光笔、右键菜单、自动保存、离线重试、冲突分支、Markdown 导出、零 console error。
5. 运维演练：备份 → 恢复到临时目录并启动健康检查；回滚到上一 release 做只读冒烟再切回。
6. 证据写入 StudyHub `docs/acceptance/<date>-<release>/`，并在任务表记录命令、结果、限制；**本地/回环通过 ≠ 公网通过 ≠ 平板实机通过**。

## 7. 已知限制（截至 2026-10-27）

- 公网 54883 仍为回环部署：无域名/DNS/80/443 授权，TLS 未上线；不得声称公网可用。
- 平板实测（V20）留待桌面交付后单独阶段。
- 服务器 360 曾整树杀进程，已由用户退出；运维文档记录该冲突。
- 本 skill 只保存接入规则与合约哈希，不保存平台源码；平台变更在 StudyHub 仓库提交。
