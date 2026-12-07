---
name: interactive-study-guide
version: 5.17
description: 将分批、来源多样、完整度不固定的学习资料（工科课程与工程数学，以及 IELTS 等语言学习资料）持续整理成面向零基础、最终能独立应考的交互式学习 HTML。采用 Core + Domain 三层结构，通用教学机制在 core/，领域适配器在 domains/（engineering 默认、ielts）。适用于概念+符号+公式+条件+推导+题型类课程，也适用于教师讲解、课堂笔记、语言素材、范文与个人经验总结类资料；支持后续任意新增、修订、替换、补充材料的增量重规划，避免知识断层、静默缩水、补丁式膨胀和考试边界误判。页面结构按读者任务选择原型，例题与训练等板块不写死。遇到 PDF/Word/PPT/扫描页/图片时，先用 core/scripts/mineru_ingest.py 经 MinerU 解析入库（parsed/<doc-id>/full.md），再读正文与图；含图像/图纸类材料（电路图、装置图、框图、波形、扫描页插图）时，按"图资产登记 → 视觉需求 → 素材降级 → 结构核验"闭环处理，不把图当装饰、也不凭文字重绘关键结构。
summary: 三层结构——core（通用教学机制、页面引擎、检查器，任何领域照跑）+ domains/<domain>（领域适配器：这类资料怎么读、知识怎么成节、页面怎么表达）+ 项目数据（由用户真实资料决定，不预设结构）。课件只提供线索，不是知识上限；模型主动补齐必要前置，并用知识依赖图、登记表、来源记录与增量状态管理保证内容不缩水、可稳定并入。图像与文字并行读取，视觉需求驱动配图，结构正确优先于交互丰富。执行支持 guided（步骤与工具支撑）/ autonomous（自主设计、等效验证）；共同质量底线不变，过程与验证按改动风险缩放。
---

# Interactive Study Guide v5.17

## 目标

把当前可见的课程资料，持续整理成一套：

**从零能读懂 → 知识不跳步 → 公式有来路与条件 → 能独立做题 → 后续新材料可稳定并入** 的学习系统。

默认领域 `engineering`（固体/材料力学、动力学、热力学、流体、传热、工程数学、微分方程及其他相近工科课程）；IELTS 等语言学习资料走 `domains/ielts/`。**领域规则只调整组织轴与表达口径，不改变下面的教学机制。**

固定的是**教学机制**，不是某一学科的公式或章节模板。

优先级：

**知识正确 > 能独立完成当前学习动作 > 依赖与考试能力覆盖 > 内容可查且不缩水 > UI 精致。覆盖和首次展示深度分别规划。**

---

## 执行方式：共同质量底线，两条路径

首次使用读本入口；后续只加载本轮相关规则，不反复通读整个 skill。先按 `core/references/execution-profiles.md` 选择 `guided` / `autonomous`：用户或项目显式设置优先；已有同类任务证据且用户允许自主时用 autonomous；能力与工具条件未知时用 guided，不靠模型自报“强大”升级，也不按模型名称硬编码。模板的 `conservative-default` 只是自动默认记录，不是固定设置，可随实际证据重新选择。

| 路径 | 过程 | 保留的自由 |
|---|---|---|
| `guided` 引导执行 | 成熟模板、可运行示例、短工作单；先把一个完整学习单元做对，再扩展 | 内容组织仍按真实课程，不固定章节、图数、表数和版式 |
| `autonomous` 自主执行 | 自定布局、组件、图解与操作顺序；以简短决策和可检查证据替代逐表填写 | 可组合原图、标注、辅助重绘及交互；允许等效验证，无需复演全部 SOP |

两者均须：知识不静默丢失；来源与补充可区分；图文式题一致；保留用户意图、原件和有效锚点；未核验项如实说明。模式不改变授权，也不能把结构检查当作内容正确的证明。

验证覆盖本轮真实改动。检查已通过且没有新改动、新失败或未解决疑点时结束，不为了“更放心”循环复测。详见执行路径 §4 与 `core/references/verification.md`。

## 0. 领域调度（Domain Dispatch）

本 Skill 分三层，动手前先确认自己在哪一层：

| 层 | 位置 | 谁决定 |
|---|---|---|
| **Core** | `core/` | 通用教学机制、页面引擎、检查器；任何领域都照跑 |
| **Domain** | `domains/<domain>/` | 这类资料怎么读、知识怎么成节、页面怎么表达 |
| **Project** | 用户资料 + 生成的 HTML + `course-state.json` | **由真实资料决定，Skill 不预设** |

执行顺序：

1. 首次读本入口与执行路径；后续从本轮任务涉及的小节、领域入口及引用继续，不重复加载无关参考；
2. **判定 domain**：
   - 用户显式指定（如“按 IELTS 领域来做”）→ 直接采用；
   - 未指定 → 按资料特征判定（工科/理科课程 → `engineering`；IELTS/语言学习 → `ielts`）；
   - 资料横跨领域时，能从用户目标判断就声明主领域 + 附属领域继续；只有不同选择会实质改变范围且无法推断时才问用户；
3. 读 `domains/<domain>/domain.md`，按它给出的加载清单加载领域规则；
4. 领域规则与 core 冲突时，core 的教学机制、增量归位与交付 Gate 优先——领域只能调整“组织轴与表达口径”，不能放松硬规则；
5. 页面同时声明领域与结构原型：`<body data-archetype="…" data-domain="…">`，页面顶部注释写清原型取舍理由与领域。

领域未注册时按 `custom` 处理（同 §8）：声明读者任务、板块清单及与最近领域的差异；在已授权学习目标内可继续，改变范围或尚缺必要偏好时才确认。已有明确用户确认要求仍保留。

已注册领域见 `domains/README.md`（当前：`engineering` 为默认、`ielts`）。

---

## 1. 材料不是一次性给全的

默认假设：当前拿到的只是“当前可见材料”，不代表全部课程，也不代表最终考试边界。

后续任何新输入都视为一次 **Material Event**。它可能是新增、补充、修订、替换、重复、纠错、不同版本、不同来源或新的考核线索；不要把输入类型写死成某几个文件名或章节名。

除非用户明确声明某范围已完整，否则：

- 当前没出现 = **尚未观察到**；
- 当前没题 = **不能直接判定不考**；
- 当前材料没写全 = **不能因此不讲必要知识**；
- 新材料到来 = 先分析影响，再局部更新，不要整页推翻重写。

若环境允许，维护 `course-state.json`，模板见 `core/assets/course-state-template.json`。

详见 `core/references/incremental-project-state.md`。

### 1.1 文档摄取（Material Intake）

材料是 PDF / DOCX / PPTX / 扫描页 / 图片时，**先解析成 Markdown 与图片，再进入教学分析**；不要凭逐页截图硬读长文档，也不要把整份材料转成图片。

固定动作（四步）：

1. **入 raw/**：原始文件放 `raw/{slides,readings,papers,misc}/`，只读，不改名不覆盖；
2. **解析**：运行 `core/scripts/mineru_ingest.py --file <path> --lang <ch|en>`（批量用 `--scan raw/`；先验质量可用 `--pages 1-5`）；
3. **读产物**：正文读 `parsed/<doc-id>/full.md`，图读 `parsed/<doc-id>/images/`，表格/公式异常时回 `content_list.json` 或原页核对；
4. **再判 impact**：把解析结果当作本次 Material Event 的内容，按 §12 做增量，不要边读边改页面。

规则与降级（无 token、超额度、扫描件、DOCX 效果差、表格错位）见 `core/references/document-ingestion.md`。图进入页面仍按 `visual-material.md` 的降级阶梯：**正文用 full.md，配图优先课程原件/页渲染裁切**，MinerU 抽图不替代精确电路图。

Token 由用户级文件或环境变量提供，**不得写入 SKILL.md、页面、示例或仓库**。脚本纯标准库、按内容哈希幂等，重复扫描不会重复消耗额度。

---

## 2. 课件是课程线索，不是知识上限

教师材料往往只告诉“有什么”，不会把每个知识拆开讲透。因此模型必须主动做 **Necessary Closure（必要知识闭包）**。

内部把知识分四类：

- **A 课程明确**：材料直接出现或明确要求；
- **B 课程隐含**：材料没展开，但当前公式、任务、解答明显依赖；
- **C 标准必要补充**：为了让零基础读者真正理解 A/B 必须补的基础；
- **D 可选拓展**：非完成当前课程与考试所必需，只在确实有帮助时折叠呈现。

A+B+C 可进入正式教学主线。D 默认放 `<details class="deep">` 或不展开。

不要把补充内容伪装成老师原话；也不要因为模型知道更多就扩成百科。

详见 `core/references/source-expansion-policy.md`。

---

## 3. 写 HTML 前先做内部施工图

按 [首次学习路线](core/references/first-learning-path.md) 选一个可核对的小任务，明确最短依赖、就地唤醒、第一例及迁移题。

首次创建先盘点当前可见材料；增量修改先读本轮材料、受影响 HTML/片段和既有状态。仅在发现跨章节依赖或范围变化时扩大检查，不每轮重扫全项目。

以下是规划维度，按影响范围维护，可合并为现有状态或一份短工作单。guided 按需使用模板；autonomous 可采用等效记录，不要求每次建立九张完整表：

1. **Coverage Baseline**：已有概念、符号、公式、条件、推导、技巧、例题、易错点；
2. **Mastery Map**：学生最终需要解释、计算、判断、建模、识别、证明或应用什么；
3. **Prerequisite Graph**：每个能力依赖哪些知识；
4. **Symbol Registry**：每个符号/术语的首现、含义、单位或用法、记号类型；
5. **Question Dependency Map**：每道题的关键解题动作依赖什么、教学地址在哪里；
6. **Material Ledger / Delta Log**：新材料相对旧状态新增、修订、冲突或强化了什么；
7. **Provenance Ledger**：每个知识节点的来源——哪份材料、哪次课、哪条笔记、定位、时间，以及用户自己的强调与批注。领域适配器可扩展字段（见 `domains/<domain>/`）；
8. **Figure Asset Ledger**：材料中承载知识的图——`fig_id`、来源与定位、可用路径、上下文、关联的知识节点/题目、完整性判断、状态；
9. **Visual Requirement Map**：每个"必须看见某个结构才能完成"的学习任务——要完成什么动作、必须看见什么、`required / helpful / unnecessary`、对应 `fig_id`、页面锚点、状态与缺口原因。

**材料读取必须文字与视觉并行**：只提取到文字、把图留成 `[IMG]` 或让图在解析中丢失，等同于材料没读完。图不要求全部进页面，但**承载知识的图必须登记并建立映射**。字段、判据、素材降级阶梯与状态阶梯见 `core/references/visual-material.md`。

这些记录服务于实际决策，不展示为学生必须经过的流程。小修只记录改变的对象、依据和核验结果；没有影响的表不重复填写。模板见 `core/assets/planning-workbench.md`。

---

## 4. 知识不缩水

修改旧页面时，不允许凭感觉“重新生成一份更清爽的”。

先把旧页面纳入 Coverage Baseline。每个已有知识项必须标记：

`保留 / 移动 / 合并 / 压缩 / 删除重复 / 纠错 / 明确移出范围`

允许减少字数，**不允许静默减少知识覆盖**。

删除重复前必须确认其中独有信息已经迁移到正式教学地址。

---

## 5. 正式教学地址 + 局部唤醒

每个核心概念只设一个 **Canonical Teaching Location（正式教学地址）**，在那里完整讲清：

**为什么需要 → 术语/符号 → 关系/公式 → 来路 → 条件/假设 → 最小示范 → 能力检查。**

后面再次遇到时按需要使用：

- `.recall`：1–3 行短提醒 + 回链；
- `<details class="bridge">`：只对当前题/当前情境需要的局部知识桥；
- `<details class="deep">`：第二种推导、证明细节、拓展边界；
- 🧾 总结：压缩复习，不重新教学。

去重不是删知识，而是减少“完整教学任务”重复出现。

---

## 6. 零基础规则：绝不允许符号、公式和方法突然出现

任何新符号第一次参与公式、图、推理或题目之前，至少要说明：

- 怎么读（必要时）；
- 表示什么；
- 单位/量纲（适用时）；
- 下标、上标、点号、偏导、向量、矩阵等记号是什么意思；
- 它是给定量、未知量、参数、常数、函数还是算子。

公式第一次正式出现时至少回答：

1. 描述什么；
2. 每一项是什么；
3. 从哪里来（定义 / 基本定律 / 本构 / 推导 / 经验 / 近似）；
4. 什么时候能用；
5. 典型误用是什么。

**“这是命名，不是推导”**、**“这是近似，不是恒等式”**、**“这是经验关系，不是基本定律”** 等角色必须明确。

交付前做 Symbol Registry ↔ 正文首现双向对账。

**页面符号表（硬要求，可机检）**：教学页须提供可定位的页面级符号表。表可折叠或放在查阅区，首读路径就地解释当前所需符号。保留标记（`<table class="sym">`，列：符号 / 读法 / 含义 / 单位 / 角色 / 首现），覆盖公式里出现的每个符号；只承载下标的记号用 `<!-- sym-ignore: i, n, k -->` 声明忽略，索引/复习页用 `<!-- sym-exempt: 原因 -->` 豁免。交付前运行 `python core/scripts/check_symbols.py page.html`，缺失符号必须为 0。表只给定义入口，不替代正文首现处的解释。

**先讲“有什么用 + 直觉”，再上公式**（`content-rules.md` §1.1）：在理解依赖处先交代用途与直觉，再给公式与适用条件。可用短例、问题、对照或读图动作，篇幅随任务调整。`check_intro.py` 逐节检查“第一个公式/表格之前有没有 ≥20 字人话”，`.tr` 目标行不算。

**一节的粒度是一个「知识事件」**（`content-rules.md` §1.2）：一节只解决一个具体困境，概念名滞后于“读者已经感到缺它”的那一刻，代数步骤不跳但要说明这一步的意义，公式后必须有一处回读（代初值／取极限／验量纲／退化）。开头禁止能力清单、符号表预热、以及并列多个“方法一/二/三”；并列只允许出现在“怎么选”的决策节，且每个方法各自要有一次完整示范。写完一节用 §1.2 末尾的七条自查逐项过。

**写完派干净上下文的子代理复审**（`first-learning-path.md` §粒度复审）：粒度是人工判定，不做机检。每写完一个单元或一次大改的章节，派隔离上下文的复审员，只给它成品入口、读者起点和一个代表性任务，不要传作者意图、自评或预期断点；复审只报问题不改稿，作者按报告修订并回验。

**示范例先给题**（`content-rules.md` §4.1 第 0 步）：任何示范推导之前，先写清「已知 / 求 / 口径」三行；教学例也算，不止练习页。缺题面的推导，读者无法判断你在解什么问题。

**推导要承接旧公式**（`content-rules.md` §4.1）：新结构/新记号/新公式第一次出现时，先指出已学过的关系，再说明本节哪个量变了；第一例写全“列关系 → 代入 → 通分 → 按幂次收项”，后续例可缩短但不得省掉决定系数落点的步骤；公式后给物理解释或自检（代边界值、退化为旧公式）。

---

## 7. 练习不是固定前置框，而是依赖审计

练习分三类：

1. **Guided Practice**：刚学完，可有短提示；
2. **Transfer Practice**：换场景/问法，不直接提示方法；
3. **Exam Practice**：尽量模拟考试，不泄露题型。

每道题先做内部 Dependency Audit：

- 所需知识已正式教过 → 不重复大段讲解，最多给标签或短提醒；
- 学过但隔得远 → `.recall`；
- 通用知识从没教过 → **回修正文，把它前移到正式教学地址**；
- 仅该题需要的特殊技巧 → `.bridge`；
- 明显超出当前课程 → 标“拓展”，不要伪装成必会。

**旧规则“每题必须有一个大前置知识块 / `#prep-*`”已经废止。**

**题图保护**：复现原题时，保留可获得的原图（`role=evidence`）及条件，与题干同时可见。可增加核验过的辅助重绘，但不能冒充或静默替换原题；改变条件/配置时明确标为教学改编并重新验证答案。原图缺失且重建依据不足时留具体缺口，不靠猜测补齐。guided / autonomous 的执行差异见 `core/references/visual-material.md` §3.1；已有用户授权无需重复确认。

页面完成后执行 **Solution-backward Audit**：从答案逐步反查正文。任何解答步骤使用了未教学的符号、公式、假设、变换、边界条件或技巧，都必须修复；答案里引用的图上标注，也必须能在正文找到解释。

练习覆盖以“能力单元”为单位，不要求每个微概念机械配一题。

**但“不按微概念配题”≠“可以没有训练”。** 凡 `exam-prep` 原型，训练量按 §8 的下限表执行，并用 `core/scripts/check_training.py` 机检；页面上一道训练题都没有，是 Gate B 失败，不是“原型的自由选择”。

---

## 8. 页面原型：先定任务，再定结构

动手前先判定：**这个页面要替读者完成什么任务**，据此选页面原型（Page Archetype）。原型决定板块的取舍，不决定板块数量。

内置原型：

| 原型 | 读者任务 | 板块结构 | 例题 / 训练 |
|---|---|---|---|
| `exam-prep`（默认） | 从零预习到能应付考试 | 总览 → 知识板块 → 📚 例题 → 📝 训练 → 🧾 总结 | 例题必备；训练必备：每单元 **≥8 题**、四层各 **≥2**、题型与考核同形（见下） |
| `principle` | 看懂某个原理 / 实验“为什么、怎么用” | 总览 → 知识板块 → 🧾 总结 | **默认关闭**，用户明确要求才加 |
| `review` | 考前压缩复习、速查 | 总览 → 知识板块（压缩表达）→ 🧾 总结 | 默认关闭 |
| `custom` | 上述都不匹配 | 声明板块清单与取舍理由；已授权范围内执行，范围不清时确认 | 按声明 |

规则：

- 原型只规定**板块类别**的必备 / 可选 / 默认关闭，不规定板块数量；知识板块内部顺序仍按 §9“读者问题”划分，课程小可合并、大可拆多个 HTML；
- **`exam-prep` 的训练下限（可机检）**：每个学习单元 **≥8 题**，四层各 **≥2**（基础 `basic` / 应用 `applied` / 读图或读表 `readchart` / 挑战 `challenge`）；**题型分布与已观察到的考核题型分布对齐**——某类题在已见考核中占 ≥1/3 时，训练中该类题不得少于总题数的 1/3（例：考核 46% 是“从曲线反推参数”，则读图反推类 ≥1/3）。容器加 `data-practice="…"`（契约见 `core/references/page-structure.md` §6.1），用 `core/scripts/check_training.py` 计数；凑不出的一层**记缺口并写明原因**，不降下限、不编题凑数。细则见 `core/references/content-rules.md` §8.1；
- 原型选择必须向用户明示（一句话即可，如“按原理讲解型组织，不含例题与训练”）；
- 页面必须声明所用原型：`<body data-archetype="principle">`，并在页面顶部注释写一句取舍理由；
- `core/assets/study-page-template.html` 是 `exam-prep` 的**完整参考实现**；其他原型从它裁剪，裁剪步骤（删 tab、同步 TABS、清跳转键、checker 期望变化）见 `core/references/page-archetypes.md`；
- 不要再把“易混淆 / 速记表 / 公式汇总”拆成多个一级复习页；统一收口到总结。

表达分层（与原型正交，所有原型都适用）：

预习层：
- 从问题/现象/对象出发；
- 单线推进；
- 表格主要用于讲完后的收束；
- 必须回答“为什么需要它”。

复习层：
- 可压缩成表格、对照、决策树、公式卡；
- 不重新做长篇首次教学。

---

## 9. 页面分块按“读者问题”，不是按笔记分类

板块和 h2/h3 应回答一个明确的读者问题或动作：

- ✅ “这个量为什么要这样定义？”
- ✅ “拿到这种边界条件后怎么开始？”
- ❌ “理论补充”
- ❌ “参数讨论”
- ❌ “其他”

新材料到来时优先把内容放回它真正回答的问题，不要追加到页面末尾形成“补丁区”。

折叠只负责降低同时可见的信息量，不能掩盖结构没想清楚的问题。

---

## 10. 学科结构允许不同

Skill 不规定统一学科主线。结构由**领域适配器 + 当前真实资料**共同决定，不写死。

Core 只要求：

- 主线能回答“先有什么、再有什么”，顺序由 Prerequisite Graph 决定，不由资料顺序决定；
- 每一段都对应一个读者问题（§9）；
- 领域特异的组织轴与主线示例写在 `domains/<domain>/`：工程见 `domains/engineering/domain.md` §3，IELTS 见 `domains/ielts/organization.md` §2。示例都只是启发，不是强制模板。

---

## 11. 考试边界用证据权重，不用“没看到”做绝对判断

Mastery Map 至少区分：

`confirmed / strongly-supported / plausible / prerequisite-only / unknown`

强正证据通常包括：
- 明确要求完成的任务；
- 多个独立材料重复出现的解题动作；
- 教师反复示范、强调、布置或评价的能力；
- 有代表性的考核材料持续出现同一能力。

负证据只有在材料**足够有代表性**时才成立。

若资料仍明显不完整：没出现某题型只能记为 `unknown / not yet observed`。

即使某知识本身不单独考，只要它是已确认题型的必要前置，就仍必须教学。

**考核材料到达时（`ASSESSMENT_REWEIGHT`）先回填覆盖表，再改页面**：题型 / 题号 / 分值占比 / 需要的解题动作 / 对应教学地址 / 覆盖状态。覆盖状态只用三种：`已教且有训练` / `已教但无训练` / `未教`；后两种必须在同一轮内修掉或登记为缺口，只更新目录不算处理。表与字段见 `core/references/incremental-project-state.md` §10，题型分布同时是 §8 训练对齐的证据来源。

---

## 12. 新材料到来时的固定增量流程

1. **Identify**：判断是全新范围、补充、修订、替换、重复还是冲突；
2. **Extract Delta**：只抽取真正新增/改变的信息；
3. **Classify Impact**：
   - `NO_STRUCTURAL_CHANGE`
   - `LOCAL_ENRICHMENT`
   - `PREREQUISITE_BACKFILL`
   - `ASSESSMENT_REWEIGHT`
   - `STRUCTURAL_REORDER`
   - `CORRECTION_OR_CONFLICT`
4. **Update Maps First**：先更新 §3 的施工图（含 Provenance Ledger）；
5. **Patch Canonical Locations**：新知识回到正式教学地址；
6. **Preserve Stability**：非必要不改稳定知识 ID、锚点和用户熟悉的导航名；
7. **Re-audit**：重新跑符号首现、依赖、题目反查、重复、正确性与技术检查。

用户指出“这个字母没解释 / 这题前面没教 / 这里太突然”时，也走同一流程，而不是原地追加一大块补丁。

---

## 13. 正确性审计

结构检查不能替代知识检查。关键结论至少审：

- 角色：定义 / 定律 / 本构 / 推导 / 近似 / 经验式是否混淆；
- 符号、单位、量纲是否一致；
- 假设、参考状态、坐标、边界/初值是否明确；
- 推导链是否缺关键步骤；
- 近似条件是否被隐藏；
- 极限/边界情形是否合理；
- 数值能否回代或满足守恒/方程/边界；
- **图、公式、文字、题目、答案是否一致**：图中元件/节点命名与正文一致；图中参数与题干一致；图上方向/极性与公式正负号一致；图上声称的路径真实闭合；答案每一步都能在图上指出依据。

图不是"配图"，它是论证的一部分。重绘、简化或补充的图必须标明性质（原始证据图 / 结构教学图 / 状态演示），并完成适用的结构核验——判据见 `core/references/visual-material.md` §5，工程图纸的核验维度见 `domains/engineering/domain.md` §8。**无法判断结构时不得标记"已验证"**，应记为 `open-issue` 并写明原因与影响。

若课程材料采用简化口径，而更完整学科表述更严格，要明确区分“本课考试口径”和“完整表述”。

若专业结论自己不确定，应验证；不要用自信语气掩盖不确定性。

---

## 14. UI 与渐进披露

guided 默认基于 `core/assets/study-page-template.html`；autonomous 可自行组合或新增组件，保留既有页面有效契约及读者可达性，不为换风格重写成熟引擎。优先复用：

- 顶层页签（**必须带滚动位置记忆**：切出存 `scrollY`、切回恢复、刷新从 `sessionStorage` 恢复；初始化 IIFE 要单独补恢复，见 `interactive-patterns.md §7**）；
- 左侧自动大纲；
- h2/h3 折叠；
- scroll-spy；
- 跨页 `gotoText()`；
- 移动端抽屉；
- MathJax；
- 键盘可访问性；
- `.recall / .bridge / .deep / .practice / .answer`。

首次学习需要的情境、示范和紧接的练手默认可见。全量符号表、可选的证明、专题延伸、第二种方法及答案按需展开。

### 图与视觉需求：先问"必须看见什么"，再问"怎么画"

**验收单位是视觉需求（Visual Requirement），不是"每个板块放一张图"。** 只要读者要完成下列动作之一，该学习任务就应标为需要图像支持：追踪连接 / 判断方向·极性·相位 / 辨认空间位置与装配关系 / 读波形与坐标 / 跟随信号流与回路 / 对照两个状态的差异。

- "每个知识板块至少 1 个视觉锚点"只是**下限提示**，不能当作视觉充分性的验收标准：一个板块可能放了一张无关图却漏掉关键结构，也可能需要"结构图 + 波形"两张才算齐；
- 需要组合图时给组合（结构图 + 半周路径、电路 + 输入输出波形、装置 + 简化模型）；
- 一张图可以覆盖多条需求，但必须说明它确实支持哪些动作；不能用"图在旁边"默认覆盖；
- 不要求每个 h2、每个概念、每道题机械配图；纯定义与纯代数通常不需要图。

判据、需求表字段、素材选择降级阶梯与状态阶梯见 `core/references/visual-material.md`。

**图有三种角色，不要混用**：`evidence` 原始证据图、`teaching` 结构教学图、`demo` 状态演示。复现原题时保留可获得的证据图；可以增加核验过的辅助重绘，或在已授权范围内制作明确标注的改编题，不能把它们冒称原题（§7、`visual-material.md` §3.1）。

### 图型分级：按教学任务定，不按"内容是否随时间变化"定

动手前先给每张图定型（A 静态结构 / B 查表取值 / C 关系演化）：

| 图型 | 典型例子 | 默认要求 |
|---|---|---|
| **A 结构识别类** | 结构图、部件/关系示意、流程框图、实物或界面照片 | **静态**；禁止为动而动，动效不增加理解就不做 |
| **B 查表取值类** | 参数表、分级表、对应关系表、符号/术语速查 | **优先可交互查表**：给一个可调量，实时高亮对应行/曲线并显示完整数值；最低限度"可调范围与详细数值可见" |
| **C 关系演化类** | 参数敏感性 / 时间演化 / 几何关系 / 图形读法 / 方法对比 / 量级感 | **按学习收益选择**：需要读者主动改变参数/状态时做交互；清晰的状态对照或连续帧足以完成任务时可静态，说明对应关系 |

**优先级：静态结构正确 + 必要信息可见 + 可读，先于交互丰富程度。** 源材料中"随时间变化"的静态图，不因为这一点就被要求重做成交互动画——判据是**当前学习任务是否需要观察状态演化**，不是素材本身的性质。交互必须承担明确的学习任务（切换半周期看完整电流路径、改电阻看读数与公式对应、改反馈参数看响应），并检查代表性状态与边界状态。交互失效时必须留下有意义的静态结构或静态解释，不得只留空白坐标轴或无内容容器。不要为了交互牺牲符号、端子与线条的可读性。

表格同样二分：**对比/收束型**（易错对照、符号汇总）保持静态；**查表取值型**按 B 类优先交互。

所有图（无论动静）都要有图注三要素：它让什么变得可见 / 应观察什么 / 最终结论是什么。交互旁必须有静态结论，读数必须与公式计算值一致。判定口径与可抄代码骨架见 `core/references/interactive-patterns.md`。

**图注不得是某条规则的唯一出处。** 三要素里的“结论”指**这张图让人看到什么结论**，不是**这个板块的知识点**。硬判据：把页面上所有图注全部删掉，正文是否仍然讲得通？讲不通 → 知识点放错了位置，必须回迁正文。图注里出现“① ② ③”“规则”“必须”“第一步”之类条目化措辞，即视为知识点外溢，必须回迁（`core/references/content-rules.md` §6）。

各领域的典型例子与 A/B/C 判定口径见对应领域适配器：工程 `domains/engineering/domain.md` §4；IELTS 等语言学习资料 `domains/ielts/page-patterns.md` §3。

模板默认依赖 MathJax CDN，因此是单 HTML 文件，不是严格离线；用户要求离线时再本地化依赖。

详见 `core/references/page-structure.md` 与 `core/references/interactive-patterns.md`。

---

## 15. 交付前四道 Gate

**每一项都要指向具体产物里的具体东西**（`fig_id`、锚点、章节号、脚本输出）；写“已检查”“内容正确”而不指向产物，视为该项未完成。最小证据形态见 `core/references/verification.md` §0.1。

### Gate A — Coverage & Incremental State
- 当前已见材料中的关键知识是否都有归宿？
- 本轮 delta 是否都处理？
- 是否误把“尚未观察到”写成“不考/不需要”？
- 重构有没有知识静默消失？
- **每条 `required` 视觉需求是否有对应图，或已记录缺口与原因？**
- **图更新有没有造成知识、标注、参数或题目条件的丢失？**

### Gate B — Dependency & Learnability
- 新建首次学习页、重排主要路线或大幅改写关键推导时，按 [独立盲审](core/references/first-learning-path.md#独立盲审) 委派隔离上下文的子代理，从默认入口遮住答案完成代表性变式。宿主、授权或资料隔离条件不足时做作者走查，并标注证据限制。局部小修只核对受影响部分。
- 检查本轮新增/改变能力的依赖；大范围重组时再选有代表性的跨节能力，不为小修固定抽三处；
- 符号首次使用前都定义了吗？
- **页面符号表覆盖了正文全部符号吗？**（`check_symbols.py` 缺失数为 0）
- 是否存在“答案会用、正文没教”的步骤？
- **有示范吗？**（最小示范能隔离当前新知识、答案可自检）
- **有训练吗？数量与题型是否达到 §8 下限？**（`check_training.py` 输出：总数、四层各几题、读图题几题）
- 若已知考核材料，训练题型分布与考核分布是否对齐？未对齐的差额是否记录原因？
- 把页面上所有图注删掉，正文是否仍然讲得通？（图注不得是规则的唯一出处）
- **首次依赖某张图的讲解，附近能不能直接看到那张图？**
- **读图所需的符号、方向、单位、极性是否已解释？**
- **是否有题目依赖一张不可见、被折叠在答案里或"见其他页"的图？**
- **读者能否从图过渡到方程或解题动作，而不是看完图仍然不知道怎么下手？**

### Gate C — Correctness
- 关键式的角色、条件、量纲、边界、近似和数值是否自洽？
- 课程明确内容与模型补充有没有混淆？
- **图、正文、公式、题目、答案是否一致（§13 五条）？**
- **重绘、简化、外部补充的图是否标明性质？**
- **适用的工程结构核验（`domains/engineering/domain.md` §8）是否完成？不能判断的项是否记为 `open-issue` 而不是"已验证"？**

### Gate D — UI / Technical
运行：

```bash
node core/scripts/check_page.js your-page.html
python core/scripts/check_math.py your-page.html
python core/scripts/check_symbols.py your-page.html
```

**`check_math.py` 的结果必须贴出，`<code>` 数学数为 0**；非零即 FAIL，不能以“渲染正常”放行——渲染正常只证明 LaTeX 没坏，不证明公式排版合规。正文裸公式与 `<sub>/<sup>` 是提示项，逐条确认（细读见 `core/references/verification.md` §D）。

布局/裁切/导航有改动时检查相关浏览器状态；交互逻辑变化时检查相关代表状态及边界。可复用未受影响的已有证据，不固定全页、全设备、全控件重跑。

Gate D 还应确认：本地图像资源存在且页面真的加载出来；图号、图引用与锚点有效；手机端与放大阅读可读；静态兜底有效；图注、替代文本与键盘操作符合实际组件需求。

**证据边界（三者不可互相替代）**：静态检查通过 = 机械层（结构/引用/文件存在）；浏览器通过 = 渲染层（真实加载、裁切、重叠）；学科内容核验通过 = 内容层（拓扑、图意、图文式题一致）。checker 只能证明结构没有明显机械问题，不能证明学科知识正确；浏览器通过也不能证明图意正确。

---

## 16. 迭代纪律

用户反馈应转化成**通用规则**，不要把某门课的具体公式写回通用 Skill。

- 教学结构问题 → `core/references/teaching-architecture.md`
- 内容表达/符号/公式问题 → `core/references/content-rules.md`
- 公式排版（`<code>` 里塞公式、裸文本、伪上下标）→ `core/references/content-rules.md` §3.1 + `core/scripts/check_math.py`
- 训练量不足、题型与考核不同形 → `SKILL.md` §8 下限 + `core/references/content-rules.md` §8.1 + `core/scripts/check_training.py`
- 逐字稿/老师原话用得太多或不该用 → `core/references/verbatim-source-adapter.md`（optional，无逐字稿时不适用）
- 新材料/版本/考试证据问题 → `core/references/incremental-project-state.md`
- PDF/DOCX/PPTX/图片怎么先解析再读 → `core/references/document-ingestion.md` + `core/scripts/mineru_ingest.py`
- 图的读取、选取、重绘、替换与核验问题 → `core/references/visual-material.md`
- 来源补全边界 → `core/references/source-expansion-policy.md`
- UI/导航 → `core/references/page-structure.md`
- 页面原型选型与裁剪 → `core/references/page-archetypes.md`
- 执行支撑、自治范围与验证收口 → `core/references/execution-profiles.md`
- 动效模式 → `core/references/interactive-patterns.md`
- 领域适配器本身的问题（判错领域、领域规则与资料不符）→ `domains/README.md`
- 工程域口径 → `domains/engineering/domain.md`
- IELTS 域口径 → `domains/ielts/domain.md`
- 用户明确要求交付到 StudyHub 时的上传契约与工具（可选）→ `core/references/platform-delivery.md`

某学科或某场考试的具体事故只能作为案例保存，不能升级成全局强制规则。案例放 `core/references/case-studies/`。

## 17. 平台托管交付（可选）

只有用户明确要求把页面交付到 StudyHub 时才读 `core/references/platform-delivery.md`。默认仍在本地生成并检查页面，不联网、不上传；用户没要求上传就不发布。

- 发布是独立显式动作：先 `package_material.py` 打包（默认 dry-run，不自动上传），需要时 `--preflight-only` 预检，确认后再 `publish_material.py` 发布并读回。目标课程/材料必须显式（`--material-id` 或 `--new-material`）；同一 `materialId` + 新包 = 新版本。完成链接必须验证可打开（API 与 Web UI 不同源时传 `--reader-base`）；报告 `readerUrlVerified=false` 时只能说上传/发布完成，不能说平台已可读。
- 上传端只依赖材料发布契约（manifest v1 + 平台 HTTP API）。兼容性用 `check_contract_sync.py` 做语义检查，不钉固定 hash；`/content` 读回不在静态契约声明内，由发布脚本运行时校验。
- 只上传学习材料：**不读取、不覆盖个人 Note/Annotation**；重建 HTML 不清个人数据，旧版本出处仍可核查。账号、域名、base URL、部署路径等可变配置由任务环境或用户私有配置提供，不写进 skill。
- 手写/平板、notes 内部协议、bridge 内部实现与服务器运维归平台；本 skill 只保留稳定引用，不追踪其内部变化，也不新增手写引擎、Air Actions 或机型假设。

---

## Resources

### Core（跨领域通用，任何领域都照跑）

- `core/README.md` —— core 层地图、硬规则清单、Domain Adapter Contract。
- `core/references/execution-profiles.md` —— 引导/自主两条路径、模式选择、简短工作单、等效验证与停止条件。
- `core/scripts/prepare_figure.py` —— 从图像或 PDF 准备原页/候选裁图/框选对照/来源记录，默认保留整页，不自动宣称图意正确。
- `core/scripts/mineru_ingest.py` —— 把 PDF/DOCX/PPTX/图片经 MinerU 解析入库到 `parsed/<doc-id>/`（哈希幂等、可增量扫描）；规则见 `core/references/document-ingestion.md`。
- `core/references/teaching-architecture.md` —— 预习教学结构、知识闭环、Canonical Teaching Location、练习梯度。
- `core/references/source-expansion-policy.md` —— 不完整材料下如何主动补齐但不过度扩张。
- `core/references/verbatim-source-adapter.md` —— **optional adapter**：有逐字稿/录像转写时才适用；引文三问、允许整条删除、位置与废引文类型、ASR 错字提醒。无逐字稿时整份不适用，不得据此判定页面不合规。
- `core/references/incremental-project-state.md` —— 分批、乱序、修订、冲突材料的项目状态与考试证据管理。
- `core/references/content-rules.md` —— 概念、符号/术语、公式/规则、推导、例子、练习的通用写法；含 §1.2 知识事件粒度（一节一个困境、命名滞后、回读、开头三不要）、§3.1 公式排版形态、§8.1 训练量下限。
- `core/scripts/check_math.py` —— 公式排版审计：`<code>` 数学数（必须为 0）、正文裸公式、`<sub>/<sup>` 数、LaTeX 容器数；退出码可接 CI。
- `core/references/visual-material.md` —— 图像材料：文字/视觉并行读取、图资产登记、视觉需求（何时必须配图）、素材降级阶梯、技术边界、图文式题一致、状态阶梯与图的增量事件。
- `core/references/page-structure.md` —— HTML 信息架构、标题层级、导航与组件契约；含 §6.1 训练容器 `data-practice` 契约。
- `core/scripts/check_training.py` —— 训练量下限审计：按 `data-practice` 数四层题量，校验总数与分层下限，报 `UNLABELED`。
- `core/scripts/check_symbols.py` —— 符号表审计：教学页必须有 `<table class="sym">`；统计正文 LaTeX 中 ≥2 次的符号，列出未在表中定义者；支持 `<!-- sym-ignore: … -->` 与 `<!-- sym-exempt: 原因 -->`；退出码可接 CI。
- `core/references/page-archetypes.md` —— 结构原型选型（考试预习 / 原理与讲解 / 复习速查 / 自定义）与模板裁剪步骤。
- `core/references/evolution-governance.md` —— 多轮修改如何归位，避免补丁式膨胀。
- `core/references/interactive-patterns.md` —— 图型分级 A/B/C、必须做交互的触发条件、可抄代码骨架、图容器契约、页签滚动位置记忆（§7）、专业术语英汉对照（§8）、侧栏推拉与字号调节（§9）、公式可复制（§10）。
- `core/references/verification.md` —— 内容、依赖、正确性和技术验收。
- `core/references/platform-delivery.md` —— 可选：StudyHub 材料发布契约、打包/预检/发布/读回命令与数据边界（不记录平台实时部署状态）。
- `core/scripts/package_material.py` —— 课程页打包 dry-run / ZIP / material-manifest 生成；默认不上传，目标材料需显式 `--material-id`。
- `core/scripts/publish_material.py` —— 显式发布：私有会话登录、上传预检、发布、读回 entry/manifest/资源/units/旧版本，并验证 reader 链接可打开（`--reader-base` 支持 API 与 Web UI 不同源）；密码来自环境变量或私有 JSON，TLS 始终校验，幂等键稳定。
- `core/scripts/check_contract_sync.py` —— 发布契约兼容检查：本地 schema/示例自洽，`--platform` 时校验平台 manifest schema 与 openapi 发布操作，输出契约指纹。
- `core/assets/material-manifest.schema.json` / `material-manifest.example.json` —— 平台导入清单契约与可校验示例。
- `core/references/case-studies/` —— 具体课程的教学事故与修复案例。
- `core/assets/study-page-template.html` —— 成熟 HTML/UI 引擎与当前规则示范（`exam-prep` 完整参考实现）。
- `core/assets/planning-workbench.md` —— 生成前内部施工图模板。
- `core/assets/course-state-template.json` —— 多轮更新的轻量状态模板。
- `core/scripts/check_page.js` —— 静态结构检查器（读取 `data-archetype` 与可选的 `data-domain`）。
- `core/scripts/slice_png.py` / `core/scripts/make_variant.py` —— 截图与交互验证辅助脚本。

### Domains（领域适配器，先读各自的 `domain.md`）

- `domains/README.md` —— 领域注册表、判定与调度规则、新增领域步骤。
- `domains/engineering/domain.md` —— 工科与工程数学（默认域）：学科主线、图型例子、内容与验证口径。
- `domains/ielts/domain.md` —— IELTS 入口：定位与边界、判定信号、加载清单、core 概念落地表。
- `domains/ielts/material-taxonomy.md` —— 资料类型判定（来源角色 × 内容性质、未知类型处理）。
- `domains/ielts/knowledge-units.md` —— 知识单元抽取与合并、来源记录（provenance）、个人痕迹保留。
- `domains/ielts/organization.md` —— 组织轴候选、从数据推出信息架构、IA 草案模板。
- `domains/ielts/page-patterns.md` —— 语言学习页面原型、与结构原型的映射、视觉锚点口径。
- `domains/ielts/incremental.md` —— 新材料并入流程与合并决策表。
