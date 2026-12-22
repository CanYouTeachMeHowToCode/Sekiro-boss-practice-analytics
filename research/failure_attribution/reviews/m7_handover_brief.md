# M7 交接评审材料（给 Codex）

写给 Codex。开发者（项目所有者）会拿这份材料和你商讨，**最终意见以开发者为准**。日期 2026-12-22。

> **第二轮之后的执行记录（2026-12-22）**
> 开发者已确认问题 5 选 E、问题 6 先交付失手位置、问题 7 选 A。研究补丁基于 `91c03ec`，已提交为 `feature/m7-handover` 的 `ed3dbb2`；文档基于 `7d156ea`，已提交到 dev `f421bd1`；本材料原版本为 `062895a`。下方保留当时的只读评审范围、原始统计、未决选项和复现命令，供独立审查时比对。执行后的定义与结果见第 0.2 节。

**这是第二轮。** 第一轮你找到的统计错误已经修好，开发者也定了按键怎么分类，见第 0.1 节。

仓库：<https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics>（公开）

## 受审对象

| | 分支 | commit | 内容 |
|---|---|---|---|
| 受审代码 | `feature/m7-handover` | `91c03ec3e3c3476cdbd64681d8c846128c6f1285` | 在基线上只新增 2 个文件：`research/game_state/occurrence_outcomes.py`、`research/game_state/tests/test_occurrence_outcomes.py` |
| 对比基线 | `dev`（受审代码的分出点） | `277a0a17dd270f9d449829e6ebab18f0e4d71d75` | [对比](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/compare/277a0a17dd270f9d449829e6ebab18f0e4d71d75...91c03ec3e3c3476cdbd64681d8c846128c6f1285) |
| 第一轮受审 | `feature/m7-handover` | `15515993a8257cd7b42c6d3fea9330c9b064553c` | [第一轮到现在的修复](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/compare/15515993a8257cd7b42c6d3fea9330c9b064553c...91c03ec3e3c3476cdbd64681d8c846128c6f1285) |
| 交接文档 | `dev` | `7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d` | `research/failure_attribution/m7_handover.md` |
| 本评审材料 | `review/m7-handover` | 基于 dev `260ab24`，只加了本文件，并把 `m7_handover.md` 换成 dev `7d156ea` 的版本，没有合并 | `research/failure_attribution/reviews/m7_handover_brief.md` |

受审代码是研究工具，不进网站，也不改分析包和后端。分出点之后，dev 只加了文档提交。

## 0. 请你做什么（评审重点）

0. **核对第一轮的修复**（[对比](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/compare/15515993a8257cd7b42c6d3fea9330c9b064553c...91c03ec3e3c3476cdbd64681d8c846128c6f1285)）：`PRESS_CLASSES`、`press_kind()`、`presses()`、`press_counts()` 和报告里按键的那一节，是否符合第 0.1 节开发者定的分类；各类是否互斥、合计等于总下数；测试是否够。
1. **问题 5、6、7**（第 4 节）：逐个给出选项（或你的新方案）、理由，以及会改变第 2 节里哪些数字或做法。
2. **代码**：`occurrence_outcomes.py` 里的 `roles()`、`outcome()`、`label()`、`study()`，是否和 `m7_handover.md` 第 2 节的定义一致。特别看这几处：
   - 起因和追击的分法：按接触时刻和打崩时刻加 `BREAK_WITH`（0.3 秒）来分；
   - 判定类的先后顺序；
   - 雷反掉了血仍算完美化解（雷反自己的扣血不算失败）；
   - 一次失手有多下起因时，取第一下；
   - 单元测试是否够。
3. **复现**：在公开节选上跑工具，结果应等于第 2.3 节；单元测试应全部通过。
4. **已定四条**（第 3 节）：只在发现会改变设计的问题时才提，并说明具体在哪。

限制：

- 只读：不改实现代码，不推送到其他分支，不合并，不跑正式测量。
- 评审意见写在回复里。如果你的环境必须提交文件，只能在 `review/m7-handover` 上新增 `research/failure_attribution/reviews/m7_handover_codex_review.md`。
- 第 2.2 节的 80 场来自开发者本机的私人日志，不在仓库里，不需要也不要去找。能复现的只有第 2.3 节。

### 0.1 第一轮评审之后

- **你找到的统计错误（P1）属实，已修。** 第一轮的代码把首次举刀（50203000）和无记录以外的所有举刀都算成了连按，和问题 6 第 5 点自己写的定义不一致。
- **按举刀的动画分类**（开发者定的，2026-12-22）。只看狼举刀播的是哪个动画，不推断意图，也不能只凭一次追按就说是乱按。`press_before()` 的去重不变，“按早了”的界线暂时也不变。
  - **首次举刀**：50203000。
  - **再举刀**：50203002。和首次举刀一样有完整的 0.2 秒窗口，但场合不同，所以单独计数；看时机时两类合在一起。
  - **连按**：50203005–50203007，唯一算“有惩罚”的一类。
  - **追按**：299060。受保护，不算连按。
  - **受击后举刀**：50206200–50206203。
  - **移动中举刀**：50203001、50203100、50203300、50203400。
  - **伞**：764 开头的 6 个。
  - **无记录**：`None`。
  - **表里没有**：其余编号，保留编号。
  - 各类互斥，合计等于总下数；同帧补按是跨各类的交叉统计。
- **测试**：先写了会失败的测试，再修。新测试检查每一类，也检查 `wolf_presses.csv` 里的每个举刀动画都有名字，不会落进“表里没有”。
- **公开节选的数和你重算的一致**。80 场也重算了。按键以外的统计都没变。

### 0.2 开发者确认后的实现与复核

执行规则以更新后的 [交接文档](../m7_handover.md) 第 6–7 节为准。以下与原始评审材料分开记录。

| 项目 | 执行口径 |
|---|---|
| 5 · E | 保留 M8 的 `met`。按 Boss、招式、阶段、动画、类型和击次核对设计参数。仅躯干代价计未化解，进入分母，不增失败。无代价接触不计，参数不明单列。天守阁第三阶段 c7110 3009 第一击判定 170 的物理参数为 1、躯干参数为 6。后续 4110 已造成失败时按失手优先。 |
| 6 · 起因 | 汇总按出招只计首因，明细保留所有起因。接触时刻排序，刀与射击各按开窗顺序编号。缺时间且影响先后时位置待核。待核、追击不能计为此前已化解。 |
| 6 · 提示 | 同一招全部失手至少 5 次且某位置严格过半才可提示。推断应对明确标注，待核不作确定陈述。 |
| 6 · 按键 | 九类、去重和窗口容差保持不变。超窗弹开和无记录格挡只作诊断，不给时机建议，不推断意图。 |
| 7 · A | 首版仅管理员可见。服务端限制涵盖化解率、汇总、详情和建议。研究补丁未开放网站接口。 |

**公开回归**在应用研究补丁后运行第 2.3 节两条 Python 命令，工具可加 `--audit-presses`。原始出招、M6、按键计数和总序分布与第 2.3 节一致。2 次 `met` 分为未化解 1 次和无代价 1 次。成功 55 次（含推断躲开 19 次），加失手 13 次及未化解 1 次，化解率 55/69（79.7%）。13 次失手按类型分为第 1 下 9 次、第 1 发 2 次、第 4 发 2 次。没有招式达到集中位置提示门槛。唯一一次超窗弹开间隔 216.8 毫秒，超过含一帧余量的上限约 0.133 毫秒。

**本机 80 场**（2026-12-22，开发者授权，用 `verify_m7.py` 跑在 `ed3dbb2` 上）：全部合计一致，复核差异 0。

- 29 次无判定接触分为 12 次未化解、17 次不计，和估算相同；化解率 2814/3486，失手仍是 660 次。
- 多起因 101 次，首因位置变化 0，位置待核 0，首因前都已化解或没碰到 142。
- 53 次超窗弹开都能按原时钟复核。34 次无记录格挡里，31 次最近是松开，3 次最近举刀超出回溯范围。
- 原始日志和逐击明细留在本机。

**Claude Code 独立审查**（2026-12-22）：没有 P0、P1。

- 补丁能干净打上；公开输出和 Codex 的 `public-report.md` 逐字一致；152 项测试全过；26 个合成边界情况都符合交接文档的口径。
- 两处小问题留给 M7：巴流的投技抓取（c7110 3009，躯干 6）还没进方案 E 的表；按键复核按三位小数对原始帧。
- 独立审查和本机核对都不改变 M8 盲测的结论。

## 1. 背景

- **项目**：只狼 Boss 练习分析。辅助程序只读游戏内存，按帧记日志；网站分析每一场。分析包是 `analysis/sekiro_analysis/gamelog/`：
  - `fights.py`：`Failure`、`Occurrence`、`Hit`，入口是 `analyze()`
  - `attribution.py`：失败的合并规则
  - `responses.py`：应对和按键证据
- **M6（已上线）**：每招“来了几次、打中你几次、打中率”。“打中”的意思是：有一次同一招的失败落在这次出招的时间里。
- **M8（已上线，2026-12-22）**：Boss 每次出招里实际到达的每一下，记下两件事实：狼的应对和结果。
  - 应对的依据分三类：
    - **游戏判定**：弹开、格挡、识破、雷反
    - **推断**：按狼最后开始的动作判断，包括垫步、跳、义手忍具、战技、进攻、举刀没挡到、没有动作
    - **待核**：看不出来、补按没依据、动作表里没有的动画
  - 结果：掉血、被打崩、死亡、双方震开；或者碰到（没掉血）；或者没碰到。
- **开发者以前定的规则**：
  - M8 只记事实，不评价。“没接触”和“看不出来”不算处理好；评价留给 M7，“结合具体招式和证据质量来定”（2026-12-12，`plan_m8.md`）。
  - 推断和待核的应对先只给管理员看。测试者只看到游戏判定和每一下的结果，由服务器端决定（2026-12-21，`plan_m8_product.md` 第 3.6 节）。
- **证据质量**：M8 第三轮正式盲测（最后一轮例行盲测，`results_m8.md`）没过门槛。原因是 2 处矛盾，都是核对工具的 bug，后来修了。推断的那组（诊断用，不设门槛）一致 27/30，复核后 28/30。
- **M7** 是练习建议，要用到按出招算的成功、失败和证据不足。CLAUDE.md 有三条约束：
  - 第 40 节：真正的成功率要等出招和应对都观察到才有效；失败次数一直有效；两种定义不能混。
  - 第 41 节：建议必须讲得清，不要不透明的分数。
  - 第 7.2 节：不说没有依据的率。
- **失败的合并规则**（`attribution.py`，开发者 2026-10-16 定）：
  - 同一招一次出手里的几下，合成一次失败；
  - 死亡并进打死你的那一下；
  - 打崩并进打崩它的那一下（`BREAK_WITH` = 0.3 秒内），也并进之后 2 秒硬直里挨的每一下（`PUNISH_WINDOW`），这次失败算打崩的那一招。

## 2. 目前进度

### 2.1 M8 产品接入（`plan_m8_product.md`）

- 第 1–5 项完成：
  - 逐击存进数据库：`fight_hits` 表，PR #87；
  - 接口：推断只发给管理员，PR #88；
  - 网页：PR #89；
  - 2026-12-22 部署到测试服务器：28 场逐场重新分析，失败和出招与部署前逐条一致；共 2055 下，待核 2 下。
- 第 6 项（交给 M7）：`m7_handover.md`，以及受审代码。

### 2.2 本机统计（私人日志，不能复现）

- **数据**：49 份日志、80 场、3739 次出招、6278 下，分析版本 log-v2。包括开发者自己的日志和一位测试者的服务器日志副本，只给合计。这是程序对日志的读法，不是盲测。
- **每次出招归一类**：从上往下，先符合哪一类就归哪一类（`outcome()`）。

| 类 | 怎么判 | 次数 |
|---|---|---|
| 失手 | 有一下是某次失败的起因 | 660（18%） |
| 连带 | 它的几下只在别的招打崩狼之后的硬直里挨到：打崩 0.3 秒之后才碰到狼的那几下是追击 | 6 |
| 待核 | 有一下待核 | 4 |
| 化解 | 碰到狼的每一下都是游戏判定，都没造成失败；完美（弹开、识破、雷反）2163，格挡 64 | 2227（60%） |
| 碰到没判定 | 碰到狼、没掉血，游戏也没给判定 | 29 |
| 躲开（推断） | 一下都没碰到狼，狼垫步或跳了 | 587（16%） |
| 没碰到 | 一下都没碰到狼，狼也没垫步、没跳：在跑、在进攻、举了刀或什么也没做 | 226（6%） |

- **M6 的“打中”和逐击的“失手”**：3739 次出招里只差 1 次。巴流的危·投技在 25.07 秒抓住狼，摔投的伤害 28.55 秒才到，已经过了这次出招结束的 26.13 秒：M6 没算打中，逐击算失手。所以 M6 的命中率不能当成功率，差别不在失败那边，而在于“1 − 命中率”把躲开、没碰到这些都当成了处理好。
- **出招最多的几招**：

| Boss | 招式 | 来了 | M6 打中 | 失手 | 完美 | 格挡 | 躲开 | 没碰到 | 碰到没判定 | 连带 |
|---|---|---|---|---|---|---|---|---|---|---|
| 天守阁弦一郎 | 强弹反斩 | 214 | 20 | 20 | 194 | 0 | 0 | 0 | 0 | 0 |
| 天守阁弦一郎 | 危·突刺 | 177 | 12 | 12 | 155 | 0 | 8 | 0 | 0 | 2 |
| 一心 | 后撤横扫 | 139 | 25 | 25 | 26 | 0 | 87 | 1 | 0 | 0 |
| 天守阁弦一郎 | 绝技·飞渡浮舟 | 122 | 46 | 46 | 75 | 1 | 0 | 0 | 0 | 0 |
| 一心 | 跳跃砸击 | 97 | 22 | 22 | 29 | 0 | 38 | 8 | 0 | 0 |
| 一心 | 拼刀反斩（剑） | 89 | 8 | 8 | 42 | 0 | 20 | 19 | 0 | 0 |
| 一心 | 危·突刺 | 78 | 1 | 1 | 69 | 5 | 0 | 0 | 3 | 0 |
| 义父 | 踩踏后跳 | 75 | 1 | 1 | 65 | 0 | 0 | 1 | 8 | 0 |
| 一心 | 满月斩（二/三阶段） | 73 | 10 | 10 | 0 | 0 | 52 | 11 | 0 | 0 |
| 义父 | 危·下段横扫 | 71 | 0 | 0 | 0 | 0 | 71 | 0 | 0 | 0 |
| 义父 | 爆竹 | 71 | 5 | 5 | 0 | 0 | 0 | 66 | 0 | 0 |

- **失手从哪一下开始**：每次失手，取它的第一下起因：是第几下（和网页一样，刀和射击分开数），那一下狼的应对，前面几下怎样了。
  - 失手 660 次：一下就完的招 335 次；多下的招 325 次，其中第 1 下就失手 172 次，前面都化解了或没碰到、后面才失手 149 次。
  - 有 101 次失手不止一下起因。
  - 起因那一下狼的应对：格挡 209（其中被打崩 46）、没有动作 159、进攻 142、垫步 91、跳 20、举刀没挡到 15、义手忍具 11、战技 7、弹开 5、雷反 1。
  - 例子：
    - **天守阁弦一郎的飞渡浮舟**：46 次失手里 20 次在第 5 下，全是前 4 下都弹开了，第 5 下垫步被打中；第 8 下 10 次，都是格挡。
    - **一心的四连火铳射击**：第 4 发失手 11 次，其中 10 次是前三发都弹开了，第 4 发格挡。
    - **一心的飞渡浮舟（长矛）**：第 1 下失手 15 次，其中 12 次狼在进攻。
- **按防御的时机**（每一下的 `press_*`，只算游戏判定的弹开和格挡；按第 0.1 节的分类，用 91c03ec 重算）：

| | 合计 | 首次举刀 | 再举刀 | 连按 | 追按 | 受击后 | 移动中 | 无记录 | 同帧补按（交叉） |
|---|---|---|---|---|---|---|---|---|---|
| 弹开 | 3213 | 2010 | 433 | 95（50203005 ×92、50203006 ×3） | 667 | 6 | 2 | 0 | 10 |
| 格挡 | 359 | 105 | 46 | 104（50203005 ×78、50203006 ×15、50203007 ×11） | 20 | 47（50206200 ×44、50206203 ×2、50206201 ×1） | 3（50203001 ×2、50203300 ×1） | 34 | 33 |

  - **完整窗口**（首次 + 再举刀）：
    - 弹开 2443 下，其中碰到时窗口已过 53 下（首次 46、再举刀 7）；按下到碰到的四分位 0.085、0.118、0.151 秒。
    - 格挡 151 下，其中窗口已过 141 下（首次 102、再举刀 39）；四分位 0.252、0.385、1.633 秒。
  - 第一轮材料里的“格挡连按 220、弹开连按 1203”是错的，就是你找到的那处。
  - **两处还要查的数**（第 4 节问题 6 第 4 点）：
    - **46 下弹开，首次举刀的窗口在碰到时已经过了。** 按下到碰到 0.217–0.25 秒，中位 0.2325，只超出 0.2 秒 1–3 帧（按 60 帧算）：超出 0.017 秒 18 下，0.033–0.034 秒 22 下，0.032 秒 3 下，0.018 秒 2 下，0.05 秒 1 下。看起来是日志里的按键时刻和游戏的窗口之间差了一两帧，不像真的按早了。公开节选里有一例：`companion_phase3_lightning.csv.gz`，第 0 场那一下 19.583 秒开始、19.699 秒碰到，按下早了 0.217 秒。
    - **34 下格挡没有按键记录。** 狼的动画是 50120104 ×7、50120105 ×5、50190100 ×5、50120102 ×4、50120700 ×3、50120101 ×2、50120201 ×2、50120302 ×2 等，可能是举刀的时间超过了 `responses.press_before` 往回找的范围，待查。公开节选里没有。
- **数据库里已经有 M7 要用的东西**：每一下挂的失败和接触时刻（`fight_hits.failure_id`、`contact_s`），失败的事件和时刻（`fight_failures.events`），不用重新分析就能算。

### 2.3 公开节选上的结果（可以复现）

在受审 commit 上，只用仓库里 `backend/tests/data/` 的 4 份公开节选：

```
git fetch origin feature/m7-handover
git checkout 91c03ec3e3c3476cdbd64681d8c846128c6f1285
python -I research/game_state/occurrence_outcomes.py --top 8
python -m pytest research/game_state/tests/test_occurrence_outcomes.py
```

- 分析包只用 Python 标准库（3.10 以上）；跑测试要装 pytest。
- 不带 `--logs` 时只读公开节选。

应当得到：

- 4 份日志、4 场、76 次出招、113 下；
- failed 13、handled_perfect 36、handled_guarded 0、met 2、avoided 19、not_reached 6、punished 0、unverified 0；
- M6 打中和逐击失手 13/13 一致，0 处不同；
- 起因那一下的位置 {1: 10, 2: 1, 4: 2}；
- 弹开 52 下：首次举刀 33、再举刀 6、连按 2、追按 11、无记录 0；完整窗口 39 下，其中窗口已过 1 下（首次举刀）；四分位 0.099、0.133、0.166 秒；
- 格挡 4 下：首次举刀 1、连按 2、受击后举刀 1（50206200）、无记录 0。

单元测试 7 个全过。开发者本机 `research/game_state/tests` 全部是 102 个通过、2 个跳过。

## 3. 已定（开发者同意，2026-12-22）

1. **躲开（推断）算成功，但标“推断”。** 化解率里含躲开，旁边写“其中 x 次是推断的躲开”。不选“只有游戏判定算成功”，因为危·下段、投技、满月斩这类本来就该跳或躲的招永远化解不了：义父的危·下段横扫 71 次全是躲开。也不选“只对该躲的招算”，那要一张每招该怎么应对的表，留到 M7 再说。
2. **没碰到不计入化解率**，旁边写次数。化解、躲开、失手加起来不到 5 次的招，只给次数、不给率。按这条，本机数据里 106 招有 88 招能给出化解率（没有招式不确定的出招）。
3. **格挡算成功，但单独一档。** 完美和格挡分开显示，M7 用来讲“挡住了，但没弹开”。
4. **连带不算这招的失败。** 失败只算打崩的那一招，和现在的失败统计一致。

化解率 =（完美 + 格挡 + 躲开）/（完美 + 格挡 + 躲开 + 失手）。没碰到、连带、待核都不计入，碰到没判定取决于问题 5。M6 的“来了几次、打中几次”照旧，和化解率分开摆，两种数不合成一个数，也不互相相除。

## 4. 第二轮评审时的待定项（原文，决定见第 0.2 节）

### 问题 5：碰到没判定怎么算（29 次出招）

**是什么**：这次出招里有一下碰到了狼、狼没掉血，游戏也没给弹开、格挡、识破或雷反；而且这次出招没有失手、没有待核。29 次碰到狼的都是那个动画的第一下。

| 招式 | 动画 | 碰到没判定 / 来了 | 第一下的设计伤害（`analysis/sekiro_analysis/gamelog/tables/*_actions.csv` 的 damage 列） |
|---|---|---|---|
| 一心 取枪回旋斩（第二阶段开场） | c5400 3015 | 17 / 25 | 物理 1、躯干 0（第二下 物理 128、躯干 18） |
| 义父 踩踏后跳 | c5060 3005 | 8 / 75 | 物理 1、躯干 15（开发者 2026-12-02 记的“不掉血、掉大量躯干”，和 wiki 一致） |
| 一心 危·突刺 | c5400 3003 | 3 / 78 | 物理 1、躯干 15（第二下 物理 128、躯干 18） |
| 天守阁弦一郎 危·投技（第三阶段） | c7110 3009 | 1 / 2 | 没查，原因不明 |

这几下当时狼的应对：垫步、没有动作、进攻、战技、举刀没挡到，都是推断。公开节选里有 2 次（第 2.3 节的 met 2）。

**看法**：前三种动画的第一下设计上就不掉血、只掉躯干，取枪回旋斩的第一下连躯干都不掉。所以“碰到没掉血”多半不是狼处理好了，而是这一下本来就不伤血：狼没弹开也没躲开，挨了躯干伤害。

**选项**：

- A. **证据不足**：不算成功也不算失败，单独列出，不计入化解率。这是我原来的推荐，开发者不确定。
- B. **算“没化解”**：计入化解率的分母，但不算失败，单独列出。代价是分母多了一类，“成功 + 失手”不再等于分母，网页上要讲清楚。
- C. **不计**：当作没碰到。
- D. **算成功**：因为没掉血。不推荐：没有游戏判定就说化解，和“没接触、看不出来不算处理好”（2026-12-12）不一致。
- E. **分开看**：设计上只掉躯干的那一下按 B，连躯干都不掉的按 C。更准，但要按动画的伤害参数分，规则多一层。

我（Claude）现在倾向 B 或 E。29 次只占 0.8%，影响最大的是义父的踩踏后跳（8/75）和一心的取枪回旋斩（17/25）。

### 问题 6：“失手在哪一下”和“按防御的时机”，是否照第 2.2 节交给 M7

还没定的细节：

1. **起因不止一下时取哪一下**（101/660）：取第一下，还是都列出来？我倾向取第一下。
2. **至少几次才下结论**：比如一招失手至少 5 次，而且某一下占一半以上，才说“多在第 n 下”。
3. **起因那一下的应对多是推断**（垫步、进攻、没有动作），讲给测试者听就碰到问题 7。
4. **按防御时机里两处还要查的数**（第 2.2 节）：
   - 46 下弹开看起来是 1–3 帧的时间差，所以“按早了”的界线可能要留余量，比如超过 0.25 秒才算。开发者暂时不改界线。
   - 34 下格挡可能是举刀太久，查清之前不用它们给建议。
5. **已定**（开发者，2026-12-22）：连按只算 50203005–50203007，其余按举刀动画分类（第 0.1 节）。“按早了”暂时还是首次举刀或再举刀在碰到时窗口已过。

我的看法：第 3 节“失手在哪一下”加上第 1、2 点的规则交给 M7；按防御的时机查清第 4 点以后再交。

### 问题 7（Claude 新提的）：M7 的结果给测试者看时，能不能用推断

**冲突**：2026-12-21 定了“推断和待核先只给管理员看”。可是 M7 的化解率含“推断的躲开”（第 3 节第 1 条），“失手在哪一下”也会讲“第 5 下你垫步”。这些给测试者看，就等于放开了推断。

**选项**：

- A. **M7 第一版只给管理员看**，开发者先在自己和测试者的战斗上看建议对不对，再决定放不放开（我推荐）。
- B. **给测试者看，含推断的都标“推断”**，等于放开 12-21 的规则。
- C. **给测试者看，但只用游戏判定和结果**：躲开只说“没碰到你”，“失手在哪一下”只说第几下和结果、不说应对。这样管理员和测试者看到的化解率不一样，要分清楚。

## 5. 附件

下面的链接都指向固定的 commit。

- **受审代码**（`91c03ec`）：
  - [`research/game_state/occurrence_outcomes.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/91c03ec3e3c3476cdbd64681d8c846128c6f1285/research/game_state/occurrence_outcomes.py)
  - [`research/game_state/tests/test_occurrence_outcomes.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/91c03ec3e3c3476cdbd64681d8c846128c6f1285/research/game_state/tests/test_occurrence_outcomes.py)
  - [和基线的对比](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/compare/277a0a17dd270f9d449829e6ebab18f0e4d71d75...91c03ec3e3c3476cdbd64681d8c846128c6f1285)
  - [第一轮到现在的修复](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/compare/15515993a8257cd7b42c6d3fea9330c9b064553c...91c03ec3e3c3476cdbd64681d8c846128c6f1285)
  - 按键表 [`wolf_presses.csv`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/analysis/sekiro_analysis/gamelog/tables/wolf_presses.csv)
  - 它调用的 [`research/game_state/regress_hits.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/91c03ec3e3c3476cdbd64681d8c846128c6f1285/research/game_state/regress_hits.py)
- **文档**（dev `7d156ea`）：
  - [`research/failure_attribution/m7_handover.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/research/failure_attribution/m7_handover.md)
  - [`research/failure_attribution/plan_m8_product.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/research/failure_attribution/plan_m8_product.md)
  - [`research/failure_attribution/plan_m8.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/research/failure_attribution/plan_m8.md)
  - [`research/failure_attribution/results_m8.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/research/failure_attribution/results_m8.md)
  - [`CLAUDE.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/CLAUDE.md)：第 7.2、40、41 节
- **分析包**（dev `7d156ea`）：
  - [`fights.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/analysis/sekiro_analysis/gamelog/fights.py)
  - [`attribution.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/analysis/sekiro_analysis/gamelog/attribution.py)
  - [`responses.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/analysis/sekiro_analysis/gamelog/responses.py)
  - [`sword_saint_isshin_actions.csv`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/analysis/sekiro_analysis/gamelog/tables/sword_saint_isshin_actions.csv)
  - [`owl_father_actions.csv`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/analysis/sekiro_analysis/gamelog/tables/owl_father_actions.csv)
- **后端**（dev `7d156ea`）：
  - [`backend/app/db/models.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/backend/app/db/models.py)：`FightHit`、`FightFailure.events`
  - [`backend/app/services/companion_service.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/backend/app/services/companion_service.py)：`hit_source`、`count_hits`、`full` 参数
- **公开节选**：[`backend/tests/data/`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/tree/7d156ea4a999c4e03bbc25d1e2dd8e7d455d114d/backend/tests/data)
