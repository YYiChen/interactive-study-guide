## v5.17 — 公式复制：多行公式与纯文本质量（修正 v5.16 的拖选方案）

用户反馈："对一些复杂公式的复制做的不是很好，**那种单独的分段的我复制不了**"。CDP 实测复现出三处独立缺陷，v5.16 的拖选方案在多行公式上不成立：

- **纯文本转换器重写**：正则版遇到 `aligned` 只删反斜杠、留下 `begin{aligned}` 字样，`&` 当正文，复制出 `=0 &&Longrightarrow λ=-2, -3 &(b`。改为递归下降（`render/arg/group/tok`）：花括号配对扫描、`\\` 换行、`&` 丢弃、`\\[4pt]` 的行距方括号一并吞掉；数学模式裸空格按 LaTeX 语义丢弃（`∇T`/`∂x`）；关系符带空格（`0 ==> λ`）。体检：全部片段 469 条脏 → 0。
- **多行透明层按行拆块**：原来一层 `nowrap` 单行文字盖住 3 行公式，拖第 2 行只能选到第 1 行末尾。改为 flex 列 + 每行一个 `.ml`，行高按 `SVG高/行数` 均分；copy 时遇到 `.ml` 补换行。
- **透明层贴 SVG 而非容器**：公式在 `.eq` 里居中（430/845px），按容器铺满会错位。外层遮罩铺满（空白处按下也能命中），内层 `.mls` 由 `MathJax.startup.promise` 后按 SVG 矩形定位。
- **SVG 文字禁止选中**：中文回退字形是真实 `<text>` 节点，从公式外拖进来会选中散字，粘出 `（重根）`。加 `.eq svg *{user-select:none}`。
- 踩坑两条：CSS 注释里写 `<text>`/`<div>` 字面量会被 `check_page.js` 当标签计数（七页齐报 `text open≠close`）；构建脚本里 JS 正则必须用 `r"""`。
- `interactive-patterns.md §10` 重写：三条根因、八步做法、四种手势的 CDP 判据。

## v5.16 — 公式可复制

用户反馈："复制不了公式，遇到不懂的想复制去问 AI；复制出来的公式要易懂，不要一个公式就换行"。

- 构建时给每个公式插入隐藏 `data-tex`/`data-plain`（LaTeX → 单行可读文本），全局 copy 监听用 TreeWalker 重建选区文本，display 公式块右上角加复制按钮。
- 坑：`data-tex` 若含 `\(...\)` 会被 `check_symbols.py` 当正文公式统计，必须去掉定界符；不能靠 `mjx.textContent` 替换（SVG 文本是零散符号）。
- `interactive-patterns.md §10` 记录规范与 CDP 实测判据。

## v5.15 — 侧栏推拉 + 字号调节

用户反馈："目录大纲本身占着位置（想能关掉/开启，从左侧推拉入画）；电脑上学字太小，想调字号"。

- `study-page-template.html`（项目 shell）电脑端侧栏由 `display:none` 改为 flex-basis/width/padding + transform 过渡，正文平滑扩展；目录按钮在电脑端也显示。
- 顶栏新增 A−/当前值/A+/复位字号控件，用 `documentElement.style.zoom`（步幅 10%，90–160%），存 localStorage `isg-fontzoom`。
- `interactive-patterns.md §9` 记录规范、zoom 验证陷阱（computed font-size 不变）与 CDP 实测判据。
- 实测：侧栏 322→0→322、正文 1087→1200；字号 100→120% 且刷新保持；130% 截图顶栏无挤压。

## v5.14.1 — 术语改为讲解就地标注（纠正 v5.14 的落点）

用户纠正：“不是说只有小结也要加呀，你直接配在页面里某个具体位置，比如说讲解的时候，直接加在里面就好了，不要在最后小结的时候才加”。v5.14 把术语只放在小结表，落点错了。

- `interactive-patterns.md §8` 重写：**讲解正文/标题首次出现处就地括注优先**，小结表降为辅助速查，明确“不能只有小结有”。
- 写入规则（来自一次失败干跑的复盘）：绝不拆词（「大 O 记号」拆成「大」会生成「一艘大（big-O notation）」）、否定词前跳过（「不收敛」）、量词紧邻的「阶/次」跳过（「二阶（order）偏导」）、正文异写法用别名（「精度阶」→「二阶精度」）、已有英文括注跳过、幂等。
- 实测：六单元讲解页共 66 条就地标注，五个检查器全绿；headless Chrome 截图确认淡灰小字可读，左侧大纲自动带英文。

## v5.14 — 页签位置记忆 + 专业术语英汉对照

出处：XJME2610 现场反馈两条。①“看到 30%，切出去看例题，切回来又要从头开始”；②“课件是纯中文的，没有英文专业名词，比如偏导方程的阶英文是 order……不需要特别多，也不用通篇英文，只要告诉我关键词对应的英文”。

- `interactive-patterns.md` 新增 **§7 页签滚动位置记忆**：切出前存 `scrollY`、切回恢复、刷新从 `sessionStorage` 恢复；明确初始化 IIFE 必须单独补恢复，且要 300/1000 ms 两次补发（MathJax 重排会夹掉首次恢复）。附 CDP headless Chrome 的可复现四步判定标准。
- 同文件新增 **§8 专业术语英汉对照**：单元小结页放 `table.term`（11–17 条，三列），总览页放跨单元高频速查；术语须经 grep 核对确在本课件出现；表前必须有 `.lead` 导语；用 `class="term"` 而非 `sym`，避免 `check_symbols.py` 误读。
- `SKILL.md` §14 把滚动记忆列为顶层页签的必需项；版本 5.14。

实测证据：u1.html 用 CDP 驱动 headless Chrome，A 页 1500 → 切 B（0）→ B 700 → 切回 A（1500）、切回 B（700）全对；写入 1234 后 reload 恢复 1234。七页五检查器全绿。

## v5.13 — 粒度复审：写完由干净上下文的子代理检查

出处：用户明确“这个还是不要机检了，但是你可以更新一下提示词，写完之后派子 agent 再干净上下文的前提下检查”。

- 粒度（§1.2）维持**人工判定**，不新增检查器——避免用词频阈值误伤正常的长推导。
- `first-learning-path.md` 新增 **粒度复审**：每单元写完后派隔离上下文复审员，只给成品入口、读者起点、一个代表性任务；五个必答问题（第一屏能否说出本节要解决什么／有没有概念在用过之后才定义／有没有突然出现的代数或符号／能否独立做出紧接的题／有没有“显然”式跳步）。复审只报问题不改稿。
- `SKILL.md` §6 接入该步骤；版本 5.13。

## v5.12 — 知识事件的粒度：一节一个困境，概念滞后命名

出处：XJME2610 U1 的现场反馈——“你能不能真的把我当成小白，从 0 开始讲一个知识点，而不是给我挑出来一大堆概念，或者在开头就给我一大堆莫名其妙的概念。你在给我每一个概念之前，都需要跟我解释这个概念是什么用的”。

复盘：旧规则的“先讲有什么用 + 直觉”只约束了**小节的第一段**，没有约束**一节装几个概念**。结果是页面合规（每节都有导语），但读者仍然觉得像概念清单——一进来是“学完你能做到 ①②③④”+ 一张符号表，然后才是教学。

- `content-rules.md` 新增 **§1.2 知识事件的粒度**：一节只承载一个知识事件（困境 → 缺口 → 工具 → 命名 → 推演 → 回读 → 自检）；八个动作含“起手给困境不给定义”“命名滞后”“一次只引入 1–3 个符号”“代数不跳步但要说明这一步的意义”“主动写出读者会犯的错并给错因”“抽象结论后给一个具体数”。
- 明确**开头三不要**：不写能力清单、不把符号表/术语表当预热、不在同一节里并列多个“方法一/二/三”。并列只允许出现在“怎么选”的决策节，且每个方法各自要有一次完整示范。
- 给出体量参考（一个事件约 1,500–2,500 字、2–4 个公式块、1 处自检）与**七条写完自查**，便于作者自检与审查者逐条核对。
- `SKILL.md` §6 接入该条；Resources 中 `content-rules.md` 的说明同步更新。

页面侧证据：按此规则重做的 U1（`site/u1.html`，四页签）七个知识事件、19 节，五检查器全绿；对照旧版同单元 9 节 21k 字但“一上来就是清单”的读感差异，主要来自命名顺序与开头结构，而不是字数。

## v5.11 — Gate B 独立盲审

重大教学改动触发独立审查。隔离作者上下文，先做迁移任务再看答案或原题，记录首个断点、修正和回验。宿主、授权或隔离不足时显式降级。

## v5.10 — 首次学习路线与独立迁移

把覆盖与首读深度分别规划。符号表移到按需查阅层。加入按任务组织、就地先修、原题对照及独立迁移走查。

## v5.9 — 先讲“有什么用 + 直觉”，再上公式

出处：XJME2620 U4A 的现场反馈——“你现在很喜欢一言不合就列公式……我希望你能从浅开始讲，先从‘这个有什么用’、直观的物理意义（几何上能带来什么作用）开始讲……可以固化到 skill 里”。

- `content-rules.md` 新增 **§1.1 讲解顺序**：有什么用 → 直觉/物理/几何 → 一句话结论 → 公式 → 数值；并给出页面写法 `p.lead`（“先说人话”）与反例/正例。
- 新增 `core/scripts/check_intro.py`：逐 `<h2>` 小节检查“第一个公式块/表格/图之前是否有人话”，把公式整段删掉后按剩余自然语言字数判定（默认 ≥20 字）；`.tr` 目标行与“符号表/路线/目录”这类导航节不算。
- `SKILL.md` §6 接入该规则与脚本。
- 页面落地：U4A 43 个小节、U4B 40 个小节全部补上“先说人话”引导段，两页 `check_intro` 从 16/20 处缺口降到 0；A 页 0.3 的写法可作模板。

## v5.8.2 — 示范例必须先给题面

出处：XJME2620 U4A 0.4「第一例：P 的五步完整走法」。用户看到的是“读图写关系 → 时域律 → 代入 → 通分 → 收项”五步，但页面上没有题面——不写已知对象、不写要求回答什么、不写本节只做什么。读者的原话是：“这是什么题目啊？你没把题目给我”。

- `content-rules.md` §4.1 由五步改六步，新增**第 0 步「给题」**：已知 / 求 / 口径三行，教学示范例同样适用（例题不是只指练习页的 `.practice`）。
- `SKILL.md` §6 加一条：任何示范推导之前先写这三行；缺题面的推导按不合格处理。
- 页面侧落地：U4A 0.4 补 `.concept` 题面（对象、单位负反馈、P 控制、三问、口径），0.5 补“题（续）”，把 PD/PI 的示范挂回同一题。

## v5.8.1 — check_symbols 的两处漏洞

真实跑全站 16 页时暴露出来的检查器缺陷，都会让“漏定义”蒙混过关：

- **不带下标的希腊字母不计入正文符号**：`LONE_RE` 只认 A–Z/a–z，于是 \(\tau\)、\(\zeta\) 这种单独出现的高频符号永远落在 INFO，表里不写也能 PASS。已把希腊字母并入 `used` 统计。修完后全站 14 页立刻从 PASS 变 FAIL（共约 40 个漏定义），说明漏洞是真的。
- **`sym-ignore` 只读第一条**：页面里分两处写 `<!-- sym-ignore: c -->` 与 `<!-- sym-ignore: π -->` 时，第二条被静默丢弃。改为合并全部 marker。

同时明确一条使用口径：\(\pi\)、\(\infty\) 这类纯数学常数不要造符号行，写 `<!-- sym-ignore: π -->` 并紧邻一句理由（“圆周率，不是本页物理符号”）；承载本页含义的希腊字母（ζ 阻尼比、σ 实部、τ 时间常数、δ(t) 单位脉冲、α 滤波系数…）必须给真行。

## v5.8 — 符号表与推导承接变成可判定规则

出处：XJME2620 U4A 的 A0 节。页面用了 \(e_{ss}\)、型别、\(K_p\)、\(\zeta\)、\(\omega_n\) 等符号，却没有一处交代它们是什么；同时从闭环框图直接跳到 \(1+G_cG=0\)、从控制器名称直接跳到 \(G_c\) 与特征方程。复盘结论：§1/§2 的规则本来就有，但**没有可交付的产物，也没有检查器**，所以三条机检全绿也拦不住。

- `content-rules.md` §1：首现定义必须写在**页面正文**；大纲里写了、页面没写，按“未定义”处理。
- `content-rules.md` §2.1（新）：**页面符号表**——`<table class="sym">`，列 = 符号 / 读法 / 含义 / 单位 / 角色 / 首现；覆盖全部符号；`<!-- sym-ignore: … -->` 处理下标，`<!-- sym-exempt: 原因 -->` 处理索引/复习页。
- `content-rules.md` §2.2（新）：概念名（型别、稳态误差、零点、根轨迹…）同样要首现定义。
- `content-rules.md` §4.1（新）：**承接旧公式，推导新结论**——承接 → 变化 → 示范（列关系/代入/通分/按幂次收项）→ 对照（保留改变结果的步骤）→ 回读（物理解释或自检）。
- `content-rules.md` §4.2（新）：系数按 \(s\) 幂次标注；开环对象与 \(G_c=1\) 闭环分列；控制器改写分子/零点时声明分析范围；图内文字不得承诺不存在的交互。
- 新增 `core/scripts/check_symbols.py`：符号表存在性 + 正文符号覆盖度，输出缺失清单，退出码可接 CI。
- `SKILL.md` §6、Gate B、Gate D、脚本清单接入该规则与脚本。

升级后，缺符号表的旧页会集体 FAIL——这是规则生效的证明，不是回归。

## v5.7.3 — 题图必须内嵌

- `content-rules.md` §8.4：读图题的图必须直接出现在题目块内，禁止用「回看 X 节」+ 跳转链接代替；同图多处出现靠构建器 id 后缀，而不是回指。
- 明确：题图不得使用带答案标注的讲解版。

## v5.7.2 — 装饰性交互禁令

- `visual-material.md` 新增：线宽滑块、高亮复选框、无对象的"全部显示"一律不加；只保留改变实质内容的参数滑块与图例开关。
- 同时规定 SVG `<text>` 内不得写 HTML 标签（`<sub>` 会原样显示）。

## v5.7.1 — 训练题题干语言规范

- 新增 `content-rules.md` §8.3：训练题与例题题干以**考试语言**为主（`.practice-en`），讲解语言折叠在 `details.practice-zh` 中，默认收起。
- 机检判据：每道 `.practice` 都必须有 `.practice-en` 与 `details.practice-zh`；`.practice-en` 去 LaTeX 后 ≥ 20 字符。
- 出处：用户要求（2026-11-15）——「给我一个英文题，然后我展开的话可以看到中文题」，并要求写入所有课程的 skill。

# Changelog

## 5.7 — 2026-11-11 — 把 6 条软规则变成可判定硬规则

来源：XJME2620 一个项目的 22 条反馈，过滤后只剩 7 条与 skill 有关（4 条缺口、3 条没执行）。
归因表与基线数字见 `core/references/case-studies/xjme2620-vibration-2026-11.md`。
本版只改 skill 文件，不动任何项目 HTML；**升级后那批旧页应集体 FAIL**，这是规则生效的证明。

### S1 · 公式必须用 LaTeX 排版（gap，影响最大）

- `content-rules.md` 新增 **§3.1 排版形态**：行内 `\(...\)`、独立成块 `\[...\]`；禁止用 `<code>`、裸文本、`<sub>/<sup>` 模拟公式。判据一句话：“读出来要念成数学的 → LaTeX；念成‘这个名字’的 → 留 `<code>`”。给出必须转/必须留两栏对照，并明确“不要正则全局替换”“不要改 MathJax 配置”。
- 新增 `core/scripts/check_math.py`：统计 `<code>` 数学数、正文裸公式、`<sub>/<sup>` 数、LaTeX 容器数；白名单覆盖文件名/路径/HTML 标签/CSS 选择器/符号表首列/代码片段/MATLAB 字面量/英文术语；`<code>` 数学数 >0 时退出码 1。
- `verification.md` §D 与 `SKILL.md` §15 Gate D 接入该脚本，要求贴出结果、`<code>` 数学数为 0。

### S2 · 练习下限与考核同形（gap）

- `SKILL.md` §7 补一句“不按微概念配题 ≠ 可以没有训练”；§8 原型表 `exam-prep` 改为带下限，并新增可判定条目：**每单元 ≥8 题、四层各 ≥2（basic/applied/readchart/challenge）、题型分布与已见考核同形（考核中占 ≥1/3 的题型，训练中 ≥1/3）**。
- `content-rules.md` 新增 §8.1 训练量下限，原 §8 内容收为 §8.2。
- `page-structure.md` 新增 **§6.1 训练容器契约**：`<div class="practice" data-practice="basic|applied|readchart|challenge">`；只标训练题，最小示范不标；缺属性记 `UNLABELED`。
- 新增 `core/scripts/check_training.py`：按属性分层计数并校验下限，非法取值 FAIL，缺层点名。
- `SKILL.md` §15 Gate B 把“有效示范**或**练习”拆成四问（有示范吗 / 有训练吗 / 与考核同形吗 / 差额记原因了吗）。

### S3 · 图注不得是某条规则的唯一出处（gap）

- `content-rules.md` §6 与 `SKILL.md` §14 补硬判据：**删掉页面上所有图注，正文仍须讲得通**；图注出现“①②③/规则/必须/第一步”即知识点外溢，回迁正文。
- `SKILL.md` §15 Gate B 增加“删图注自检是否通过”。

### S4 · Gate 必须留证，自述不算证据（gap）

- `verification.md` 新增 **§0.1 证据形态**：A/B/C 每项都要指向具体产物（`fig_id`+读图动作 / 符号表行→首现锚点 / 每层题数 / 公式角色+条件）；写“已检查”视为未完成。三层证据边界表把两个新脚本归入机械层。
- `SKILL.md` §15 开头加同一约束。

### S5 · 逐字稿/原话使用适配器（project-specific → optional）

- 新建 `core/references/verbatim-source-adapter.md`，文件头声明 **optional adapter**：无逐字稿/录像转写时整份不适用，不得据此判定页面不合规，也不得要求补造引文。
- 内容限于：引文三问、允许整条删除且删了不许补、位置在知识点讲完之后、五类废引文、ASR 错字提醒。
- `SKILL.md` §16 与 Resources 均标注 optional；**未写成“每节必须有老师原话”**。

### S6 · 考核材料到达必须回填对照表（gap）

- `incremental-project-state.md` 新增 **§10**：`ASSESSMENT_REWEIGHT` 时先产出“题型/题号/分值占比/解题动作/教学地址/覆盖状态”表，覆盖状态只用 `已教且有训练`/`已教但无训练`/`未教`；后两种同轮修掉或登记缺口，不得只更新目录。
- `SKILL.md` §11 末尾接入，并说明该表同时是 §8 训练对齐的证据来源。

### 没做的（有意）

- 未改 MathJax 配置（渲染器没坏，问题在写法）；未改 `check_page.js` 既有检查项（多项目共用契约，新检查放独立脚本）；未把某门课的公式、章节、Example 编号、素材管线写进 core（案例留在 `case-studies/`）。
- 新增 `core/scripts/test/test_checkers.py`（15 个用例）：把“不误报”做成可复跑的证据。

## 5.6 — 2026-10-28 — 轻量上传入口与发布契约兼容检查

把平台交付收窄为“可选、显式”的轻量上传入口：默认仍在本地生成和检查页面，教学规则不变。

- `SKILL.md` §17 收窄为可选的平台交付入口；手写/平板、notes 内部协议、bridge 内部实现与服务器运维明确留给平台，skill 只保留引用。
- `core/references/platform-delivery.md` 重写：只保留材料发布契约、打包/预检/发布/读回命令与数据边界；删除硬编码平台路径、部署拓扑、实时状态与笔记 ETag 细节，改为引用平台文档。
- `core/scripts/check_contract_sync.py` 从五个固定 SHA256 改为发布契约兼容检查：本地 schema/示例自洽；`--platform` 校验平台 manifest schema 仍接受本 skill 的 manifest、openapi 仍声明上传/预检/发布/读回操作；输出契约指纹，`/content` 读回标记为运行时校验。不再用改 hash 掩盖漂移。
- `core/scripts/publish_material.py` 显式目标（`--material-id` / `--new-material` 确定性 UUID）、`--credentials` 私有配置、`--preflight-only`、内容派生的稳定幂等键、读回 entry/manifest/非 HTML 资源 sha256/units/旧版本可读性、`--platform-root` 发布前契约检查；`--reader-base` 与 reader 链接验证（HTTP 200 + text/html + SPA 根节点，报告 `readerUrlVerified`）；删除过时的默认 base；明文仅限 loopback 或显式 `--allow-plaintext`。
- `core/scripts/package_material.py` 的 `generatorVersion` 读取 SKILL.md 版本；manifest 缺 `--material-id` 时打印随机 id 并警告重试会指向不同材料。
- `core/assets/material-manifest.example.json` 同步版本。
- 测试补到契约兼容/不兼容、显式目标、确定性 id、凭据不泄露、随机 material id 警告、reader URL/页面判定/跨源验证/明文拒绝等用例（22 个）；旧测试保持不变。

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
python core/scripts/check_contract_sync.py --platform <平台仓库根目录>
node core/scripts/check_page.js page.html --platform --manifest manifest.json
python core/scripts/package_material.py page.html --write out.zip --manifest manifest.json --course-code DEMO101 --course-title "Demo" --material-title "Demo guide" --material-id <uuid>
$env:STUDYHUB_PASSWORD='...'; python core/scripts/publish_material.py --base <平台 URL> --zip out.zip --course-id <uuid> --material-id <uuid> --title "Demo guide" --username <账号> [--preflight-only]
python -m unittest core/scripts/test/test_platform_tools.py -v
```

### 说明

- 5.4 的材料摄取（MinerU）改动是任务开始前工作区里已有的未提交工作，本版本提交不包含它；原工作保留在工作区。
- 本版本提交只含平台托管相关改动，未 push 到远端仓库。
