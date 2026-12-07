# Document Ingestion · 材料先解析，再阅读

本文件管一件事：**当材料是 PDF / DOCX / PPTX / 图片时，先把它解析成可检索的 Markdown 与图片，
再进入教学分析**。它不规定课程内容，只规定“材料怎么进项目、落在哪里、怎么复用”。

适用：任何领域（engineering / ielts / custom）。扫描讲义、教材章节、历年卷、教师手写页、PPT 导出件都走这条。

---

## 1. 触发条件

满足任一即触发：

- 用户给出 `.pdf` / `.doc` / `.docx` / `.ppt` / `.pptx` / `.png` / `.jpg` 材料；
- 项目 `raw/` 下出现上述文件；
- 现有材料只有图片或扫描页，正文不可复制；
- 用户说“这份 PDF 你直接看”但页数多、双栏、公式/表格密集。

**不要**在没有解析结果时凭“读了几页截图”下结论；也不要把整份 PDF 转成图片逐页看——那会丢表格结构与公式。

## 2. 目录与 ID

在**项目根**建立（脚本会自动建）：

```
raw/                        原始文件，只读；建议 raw/slides、raw/readings、raw/papers、raw/misc
parsed/<slug>-<sha1_8>/     MinerU 产物，一文档一目录
    full.md                 正文；图片链接统一 ./images/xxx
    images/                 抽出的图
    content_list.json       结构化块（若返回）
    meta.json               来源、sha256、bytes、chars、images、模型、页数、耗时
.workbuddy/mineru/
    index.json              doc-id ↔ 源文件 ↔ 状态
    .token                  项目级 token（可选；不要提交）
    logs/
```

`doc-id = slug(文件名)-sha256 前 8 位`。**内容哈希决定身份**：同一文件重复扫描自动跳过；
文件被替换会生成新 id，旧结果保留可对照。不要手动重命名 `parsed/` 下的目录。

## 3. 命令

脚本：`core/scripts/mineru_ingest.py`（纯标准库，无需安装依赖）。

```bash
# 单文件（在项目根执行）
python <skill>/core/scripts/mineru_ingest.py --file raw/readings/ch2.pdf --lang en

# 只解析前 5 页（省额度、先验质量）
python <skill>/core/scripts/mineru_ingest.py --file raw/papers/exam.pdf --pages 1-5

# 增量扫描整个 raw/
python <skill>/core/scripts/mineru_ingest.py --scan raw/

# 换项目根（不在项目根执行时）
python <skill>/core/scripts/mineru_ingest.py --root "D:/course" --file "D:/course/raw/x.pdf"

# 只打印计划，不联网
python <skill>/core/scripts/mineru_ingest.py --file raw/x.pdf --dry-run

# 离线自测（不消耗额度）
python <skill>/core/scripts/mineru_ingest.py --self-test
```

常用参数：`--model pipeline|vlm`（默认 pipeline；复杂版式用 vlm）、`--lang ch|en`、
`--ocr`（扫描页）、`--force`（哈希相同也重解析）、`--wait`（最长等待秒）、`--api-base`（私有部署）。

## 4. Token 与额度

解析顺序（前者优先）：

1. `--token`；
2. 环境变量 `MINERU_TOKEN`；
3. `<项目>/.workbuddy/mineru/.token`；
4. `~/.workbuddy/mineru/.token`（用户级，推荐：一次配置，所有项目共用）；
5. `~/.mineru/config.yaml`（官方 CLI 的配置）。

**安全**：token 是账号凭据。不要写进 `SKILL.md`、页面、示例、提交到仓库；
用户级文件只放 token 本身；聊天里出现过 token 应提醒用户重置。

额度（2026-10 官方口径，来源 mineru.net 与 API 文档）：

- 免费 token；高优先级约 **2000 页/天**；超出后**降优先级、不计费**；
- 单文件 **≤200 MB、≤600 页**；批量 ≤200 个；上传链接 24 h 有效；
- 支持 PDF、DOC、DOCX、PPT、PPTX、HTML、PNG/JPG/JPEG/WebP。

## 5. 解析之后怎么读（硬规则）

1. **正文**读 `parsed/<id>/full.md`，不要回头逐页看 PDF 截图；
2. **图**先读 `images/`，但**进入页面的图**仍按 `visual-material.md` 的降级阶梯处理：
   优先课程原件/页渲染裁切；MinerU 抽图适合“图文混排的原始插图”，不适合替代精确电路图；
3. **表格**以 `full.md` 的 HTML/管道表为准；若表格被拆散，回 `content_list.json` 或页渲染核对；
4. **公式**以 `full.md` 的 LaTeX 为准；`$...$` 未闭合或明显断裂的位置，回原页核对后再用；
5. **页码映射**：`meta.json` 记录来源文件；引用时写“材料 + 页/张”，不要写 doc-id 当页码。

## 6. 失败与降级

| 现象 | 处理 |
|---|---|
| 无 token / 401 | 按 §4 配置；不要改用截图硬读长文档 |
| 超出额度（排队很慢） | 用 `--pages` 先解析关键页；第二天补全 |
| 扫描件正文为空 | 加 `--ocr`；仍失败则按页渲染 + 人工核对 |
| 表格错位/公式断裂 | 保留 `content_list.json`，以页渲染核对；页面里宁可用原图裁切，不要用错表 |
| DOCX/PPTX 效果差 | 先在 Office 里导出 PDF，再解析（本脚本也接受 PDF） |
| 同一文件反复解析 | 正常应被哈希跳过；只有 `--force` 才会重跑 |

**未解析成功时**：在交付说明里写“该材料尚未解析/仅抽查”，不要把猜测写成原文。

## 7. 与其他材料流程的衔接

- 页渲染（用于裁图）与 MinerU（用于正文）是两条线，互不替代：
  图优先页渲染裁切，正文优先 `full.md`；
- 若项目已有网页版 MinerU 导出（`MinerU_html_*.html`），可继续用旧解析器；
  新流程统一落 `parsed/`，两者可并存，但**同一份材料只选一条**，避免双份正文漂移；
- 每次 Material Event 先入库、再判 impact（`incremental-project-state.md`），不要边读边改页面。

## 8. 验收

- [ ] `meta.json.sha256` 与源文件一致；
- [ ] `full.md` 中所有 `./images/...` 可打开；
- [ ] 重复 `--scan` 不重复解析；
- [ ] 页面里引用的正文/图/表能在 `parsed/<id>/` 或页渲染里指回具体位置；
- [ ] 未解析成功的材料已在交付说明中标注。

---

## 9. 实现备注（跨项目复用时要知道的）

这些是实测结论（2026-10，Windows + 本地 HTTP 代理）：

1. **传输**：若环境设置了 `HTTP(S)_PROXY`，Python `urllib` 可能被代理 reset；脚本优先调用系统 `curl`（自动探测），失败才回退 urllib。
2. **上传**：`/api/v4/file-urls/batch` 返回的是对象存储预签名 URL。必须用 `curl -T <file> <url>`（不加 `Content-Type`）；
   用 `--data-binary` 或自行加 `Content-Type` 会 403（签名不匹配）。
3. **限页**：`page_ranges` 必须放在 `files[]` 的**每个文件对象**里；放在请求顶层会被忽略，整份文件照解析（白耗额度）。
   单页写成 `1-1`，多段 `2,4-6`。
4. **覆盖**：`--force` 或有新版本时，旧 `parsed/<doc-id>/` 与临时解压目录会被重命名进 `.workbuddy/mineru/_trash/`，
   不做删除；需要回收空间时人工清理。
5. **状态**：`waiting-file` 表示只拿到上传地址但文件未落盘（通常是上传被 403/网络中断）；`pending → running → done` 才是正常链路。
6. **页数**：`meta.json.pages` 依赖返回体字段，某些批次为 `null`；以 `extract_progress.total_pages` 或原文件页数为准。
7. **额度**：整份解析不按 `--pages` 计费之外的额外消耗；失败在 `waiting-file` 阶段通常不计页数，但会留下空批次。

排障顺序：能否 `curl https://mineru.net/` → token 是否 401 → 上传是否 403 → 批次 state → zip 是否可下载。
