# 案例 · XJME2620 振动与控制（2026-11）

> 用途：记录 v5.7 的改动来源与归因，供后续执行者理解“为什么新增这几条规则”。
> 这是**案例**，不是规则文本。本文件里的课程公式、章节号、页码只作为证据，不得反向写进 `core/` 的规则正文。
> 项目侧反馈原文：`XJME2620 Vibration and Control/sources/u2u3/QUESTIONS.md`（Q01–Q22）；本文件只收与 skill 有关的 7 条。

## 1. 背景

- 项目：`C:\Users\32126\Desktop\Leeds Homework\Semester 5\XJME2620 Vibration and Control`，U2–U3 六个章节页 + 两个旧页。
- 反馈量：22 条（Q01–Q22）。**过滤后只有 7 条与 skill 规则有关**，其余是项目事实（批次、页数、具体缺陷位置、老师叙事顺序、模拟考分布），留在项目文档里。
- 过滤问题：*这条经验依赖“这门课恰好有录像、逐字稿、页时间轴、PPT 页图”吗？* 依赖 → 只写 optional adapter；不依赖 → 才能写 core。

## 2. 归因表

归因三选一：`SKILL_GAP`（规则没有）/ `NON_COMPLIANCE`（规则有，没执行）/ `PROJECT_SPECIFIC`（不该进 core）。
“升级前行号”指 v5.6 文件里的行号；“升级后落点”指 v5.7。

| # | 经验（来自项目反馈） | 归因 | 依据（升级前实测） | 升级后落点 |
|---|---|---|---|---|
| 1 | 正文公式用 `<code>`/裸文本，无 LaTeX | **SKILL_GAP** | `content-rules.md` §3（v5.6 行 24–35）只讲“公式首现要回答什么”，全文 **0 次**出现 LaTeX / MathJax / 排版；没有任何一处规定“公式该用什么标记写” | `content-rules.md` §3.1 排版形态；`core/scripts/check_math.py`；`SKILL.md` §15 Gate D；`verification.md` §D |
| 2 | 页面 0 例题 0 训练，仍被判合规 | **SKILL_GAP** | 三处松口叠加：`SKILL.md` §7（v5.6 行 218）“不要求每个微概念机械配一题”只否定了上限，没给下限；§8（v5.6 行 230）`principle` 例题训练“默认关闭”；§15 Gate B（v5.6 行 413）“有效示范**或**练习”。核 `core/` 全部 references，**0 次**出现题量下限 | `SKILL.md` §7、§8（下限）；`content-rules.md` §8.1；`page-structure.md` §6.1（`data-practice` 契约）；`SKILL.md` §15 Gate B；`core/scripts/check_training.py` |
| 3 | 关键规则只写在图片 caption 里 | **SKILL_GAP** | `content-rules.md` §6（v5.6 行 75）要求图注写“结论是什么”，**只有下限没有上限**——于是把“三条规则”塞进 caption 也算满足三要素，正文只剩一句 | `content-rules.md` §6（删图注自检）；`SKILL.md` §14；`SKILL.md` §15 Gate B |
| 4 | 每节开头无条件放“老师原话” | **PROJECT_SPECIFIC** | 核 `core/` 全部 references：**0 次**出现 原话 / 引文 / quote。既没有“必须有”，也没有“怎么用”——这是本项目素材形态（有录像与逐字稿）派生的做法，不具普遍性 | 新建 `verbatim-source-adapter.md`（**optional**，前置条件=有逐字稿）；`SKILL.md` §16 与 Resources 标注 optional |
| 5 | 一阶 vs 过阻尼二阶缺图形对比 | **NON_COMPLIANCE** | 规则已有：`content-rules.md` §6（v5.6 行 65）“对照两个状态的差异 → 该学习任务需要对应图像支持”，`SKILL.md` §15 Gate A 要求 `required` 视觉需求有图或记缺口。缺的是执行，不是规则 | 不加新规则。落 `SKILL.md` §15 Gate A 证据要求（`verification.md` §0.1：每条 `required` → `fig_id` + 一句读图动作）；本案例作反例记录 |
| 6 | 终值定理/导数定理只给结论不给条件 | **NON_COMPLIANCE** | 规则已有：`content-rules.md` §3（v5.6 行 26–33）要求回答“成立条件”“典型误用”，`SKILL.md` §15 Gate C 要求审“条件”。页面直接给结论 | 不加新规则。落 `verification.md` §0.1 Gate C 证据（每个关键公式 → 角色 + 成立条件）；本案例作反例记录 |
| 7 | λ（U1）→ s（U2）符号切换无声明 | **NON_COMPLIANCE** | 规则已有：`content-rules.md` §2（v5.6 行 22）“同一符号在不同章节或语境含义变化时必须重新声明”；`SKILL.md` §6 首现规则同理 | 不加新规则。落 `verification.md` §0.1 Gate B 证据（符号表每行 → 正文首现锚点）；本案例作反例记录 |

**7 条里 4 条是缺口、3 条是没执行。** 后 3 条如果也写成新规则，会让 core 膨胀却一条都没被执行——这正是 v5.7 只动 4 处 core 的原因。

## 3. 基线数字（本轮升级前，供 HTML 修正阶段对照）

口径：`python core/scripts/check_math.py <page> --json` 与 `python core/scripts/check_training.py <page> --json`，2026-11-11 实测。四层分布顺序为 `basic/applied/readchart/challenge`。

| 页面 | `<code>` 数学数 | 正文裸公式 | `\(` | `\[` | `<sub>/<sup>` | 训练题数 | 四层分布 | 原型 | 未标注 `.practice` |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| `XJME2620_U2A_Laplace_TF_v1.html` | 28 | 172 | 232 | 33 | 0 | 0 | 0/0/0/0 | principle | 0 |
| `XJME2620_U2B_First_Second_v1.html` | 42 | 168 | 255 | 21 | 2 | 0 | 0/0/0/0 | principle | 0 |
| `XJME2620_U2C_Higher_Complex_v1.html` | 29 | 62 | 83 | 18 | 0 | 0 | 0/0/0/0 | principle | 0 |
| `XJME2620_U3A_ClosedLoop_v1.html` | 58 | 59 | 62 | 29 | 2 | 0 | 0/0/0/0 | principle | 0 |
| `XJME2620_U3B_Stability_Routh_v1.html` | 65 | 147 | 126 | 40 | 0 | 0 | 0/0/0/0 | principle | 0 |
| `XJME2620_U3P1_ClosedLoop_Sample_v1.html` | 43 | 49 | 46 | 23 | 2 | 0 | 0/0/0/0 | principle | 0 |
| `XJME2620_U2_OpenLoopResponse_v1.html`（旧页） | **346** | 325 | 1 | 89 | 10 | 0 | 0/0/0/0 | exam-prep | 0 |
| `XJME2620_U3_Stability_Routh_v1.html`（旧页） | 0 | 70 | 146 | 15 | 0 | 0 | 0/0/0/0 | exam-prep | 12 |
| `XJME2620_Lab2_FromZero_v1.html` | 0 | 57 | 223 | 19 | 0 | 0 | 0/0/0/0 | exam-prep | 10 |
| `XJME2620_CT2_Index_v1.html`（索引页） | 0 | 17 | 46 | 0 | 0 | 0 | 0/0/0/0 | principle | 0 |

读法：

- **`<code>` 数学数**是硬判据。旧页 346 处，说明该页几乎把公式当代码写；`U3_Stability_Routh_v1` 已为 0，说明这条规则是可以做干净的。
- **正文裸公式**是提示项，含单位写法（`N/m`）与比值，改前改后同口径比较即可，不要跨口径比。
- **训练题数**全为 0：六个新章节页是 `principle` 且确实没训练；两个旧页与 Lab2 有 `.practice` 容器但**没有 `data-practice` 属性**，因此计为 `UNLABELED`（10–12 个），不计入下限。这正是“不加属性就无法验收”的现场证据。

## 4. 预期结论

**升级完成后，这批旧页面在新规则下应当集体 FAIL**（公式排版与训练下限两项）。这是规则生效的证明，不是 skill 的 bug。

- 不要把下限调低到旧页能通过；
- 不要为了让旧页好看而放宽 `check_math.py` 的白名单；
- 修正按项目侧 `FIX-HTML-PROMPT.md` 的分批执行，改完用同一组脚本重跑，与本节数字相减才是“改了多少”的证据。

## 5. 明确没进 core 的东西

以下都是这个项目的工程做法，不是通用规则（`SKILL.md` 与 `core/` 均未引入）：

| 项目做法 | 为什么不能进 core |
|---|---|
| 课程视频下载、`.srt` 逐字稿、`page_times.csv` 页时间轴、PPT 帧截图与压缩 | 依赖“这门课有录像 + PPT + 转录”，多数课程不具备 |
| `{{IMG:path\|caption\|FIG\|VR\|source}}` 标记语法、`tools/build_chapter.py` 构建器 | 项目自有构建链，换项目即失效 |
| 按老师课堂叙事顺序排列知识板块 | 用户个人偏好（本项目明确要求），不是通用教学规则 |
| 具体公式与编号（拉氏变换、Routh 表、ζ/ωn、Example 21 等） | 学科内容，进 core 会污染其它领域 |
| MathJax 本地化 / 配置对象 | 渲染器无关；本项目走 MathJax 3 默认即可，问题在写法不在配置 |
| 模拟考 35 题、46% 读图这类分布 | 单次考核事实，只在项目状态里有效 |

## 6. 复盘

1. **规则写了不等于会执行**：7 条里 3 条是现成规则没执行。加规则前先确认旧规则为什么失效——这次失效原因是“上限被当成下限”（#2）与“三要素只规定写什么、没规定不该写什么”（#3）。
2. **可判定性决定生死**：能被脚本数出来的规则（`<code>` 数学数、四层题数）才会被执行；写成形容词的规则（“要讲清楚”）只会被复述。
3. **别让规则迁就产物**：#5–#7 的正确处理是回改页面，而不是给页面补三条豁免。
