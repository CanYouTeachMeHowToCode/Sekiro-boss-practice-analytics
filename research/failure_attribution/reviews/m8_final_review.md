# M8 成品审阅：查缺补漏（附 M7 计划草案）

写给开发者（项目所有者）和 Codex，**最终意见以开发者为准**。日期 2026-12-22。

- 仓库：<https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics>（公开）
- 文档基线：`dev` `3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4`
- 测试服务器：dev `b329e58`。从那以后 dev 上只改了研究工具和文档，分析、后端、网站、辅助程序和部署配置都没动，所以服务器上就是当前的 M8。

开发者已确认 M8 完成（2026-12-22）。这份文档用来最后查缺补漏：交付了什么、凭什么说它可用、和之前的测试版本相比改了什么、还有哪些风险。第 7 节附上 M7 计划草案，它的决定还没定。

## 0. 请你做什么

1. **查漏**：第 2 节的交付清单对照 `plan_m8.md`（第 1–32 条）和 `plan_m8_product.md`（第 1–6 项），有没有计划里说了却没做、或者做了却和文档不一致的地方。
2. **查风险**：第 5 节有没有漏掉的风险，排序是否合理；第 6 节的问题逐条给意见。
3. **M7 计划**（第 7 节，可选）：D1–D7 每条给出选项和理由。
4. 只读：不改代码，不提交、推送或合并，不跑正式测量。本机的私人日志、录像和测试者数据不在仓库里，不需要也不要去找。

## 1. M8 是什么

Boss 每次出招里实际到达的每一下（每一段攻击判定），从辅助程序日志里狼自己的动画读出两件事实：

- **应对**：
  - 游戏判定：弹开、格挡、识破、雷反；
  - 推断：按狼最后开始的动作判断，有垫步、跳、义手忍具、战技、进攻、举刀没挡到、没有动作；
  - 看不出来。
- **结果**：掉血、被打崩、死亡、双方震开；或者碰到但没掉血；或者没碰到。

每次失败都追到造成它的那几下。M8 只记事实，不评价；评价交给 M7。只覆盖辅助程序记下的战斗：天守阁弦一郎、巴流、一心、义父。上传的录像仍然只有失败次数。

## 2. 交付清单

| 部分 | 在哪 | 怎么进的 dev | 状态 |
|---|---|---|---|
| 逐击识别 | `analysis/sekiro_analysis/gamelog/responses.py`；`fights.py` 的 `Hit`、`Failure.hits` | `feature/m8-responses` 合并（dev `6bb2761`，2026-12-19）；版本 `log-v2`（PR #84） | 2026-12-20 部署 |
| 狼的动作表 | `tables/wolf_classes.csv`（1741 行）、`wolf_presses.csv`（20 个举刀动画）、`attack_posture.csv`（618 行）、`non_physical_attacks.csv`（39 行） | 同上 | 由游戏文件里狼的全部 2327 个动画整理；归类方式开发者批了（2026-12-16） |
| 测量和核对工具 | `research/game_state/`：`m8_label.py`、`m8_measure.py`、`m8_settlement.py`、`record_session.py`、`game_status.py`、`sekiro_state.py`、`measure_prep.py`、`review_export.py` 等 | 同上 | 三轮正式测量用过，结果见第 3 节 |
| 日常回归 | `research/game_state/regress_hits.py` | 同上 | 第三轮之后改动的唯一常规核对（计划第 31 条） |
| 逐击入库 | `fight_hits` 表，迁移 `7c2e5a9d4b16`；worker 写入；重新分析和删除时一起清理 | PR #87 | 2026-12-22 部署 |
| 接口 | 报告和汇总新增逐击字段；推断和待核只发给管理员（服务器端决定） | PR #88 | 2026-12-22 部署 |
| 网页 | 时间线逐击、失败“来自”、逐击表；中英文、窄屏 | PR #89 | 2026-12-22 部署，开发者看过第 5 场 |
| 交给 M7 | `m7_handover.md`；`research/game_state/m7_rules.py`（规则 `m7-e-v1`）和 `occurrence_outcomes.py` | PR #90、#91 | 研究用，不进网站 |
| 文档 | `plan_m8.md`、`results_m8.md`、`plan_m8_product.md`、`m7_handover.md`；CLAUDE.md、README、ROADMAP（中英文） | 直接进 dev（`3a34659`） | 已标完成 |

和计划不一样、开发者已同意的地方：

- 汇总里“统计了 n / m 场”只在有战斗没做逐击分析时才写（2026-12-22）。
- 正式测量没有达标，开发者凭日常回归接受（见第 3 节）。

## 3. 凭什么说它可用

**正式测量**（`results_m8.md`）：

| 轮 | 冻结版本 | 结果 |
|---|---|---|
| 第一轮（12-16） | `4617d19` | 未达标：推断的应对盲标一致 40/50 = 80%（Wilson 95% 区间 67%–89%），门槛 90% |
| 第二轮 | `fec418d` → `fca35f2` | 两次作废：一次没录像，一次夜叉糖把狼的躯干上限减半 |
| 第三轮（12-19） | `97490cd` | 未达标：自动核对有 2 处“痕迹和识别矛盾”，查明是核对代码的错，程序答对了 |

第三轮的其他结果：

- 游戏判定的弹开 332 下，其中强证据 279 下；
- 录像段里程序找到的 47 下开发者全部确认，没有漏的也没有多的（漏掉的 95% 区间 0–7.6%）；
- 推断的 30 个一致 27/30（区间 74%–97%），复核后 28/30。

第三轮是最后一次常规盲测（开发者 2026-12-19 定）。之后的改动只用日常回归，而日常回归只是两个版本互相对比，不是准确率。

**自动测试**：

- CI 四项（backend、frontend、integration、docker）在 dev `8ca668e` 通过；
- `research/game_state/tests` 在 dev 上 126 个通过、2 个跳过（CI 不跑这些）。

**部署和数据**：

- **2026-12-20**（`4e91f00`）：28 场逐场重新分析，只少了 3 次夜叉糖造成的假失败（308 → 305）。
- **2026-12-22**（`b329e58`）：
  - 28 场再逐场重新分析，失败和出招与部署前逐条一致；
  - 共 2055 下，待核 2 下；部署时服务器上的全部 305 次失败都追到了造成它的那几下；
  - 非管理员账号拿不到推断；
  - 端到端：上传公开节选，结果和直接分析一致。

**评审**：

- M8 识别和测量规则：Codex 多轮外部评审（2026-12-12 到 12-19，见 `plan_m8.md` 第 11、19、30 条）；
- M7 交接：Codex 两轮，第一轮的 P1 已修；
- Claude Code 独立审查：没有 P0、P1。

## 4. 和之前的测试版本相比

M8 开始前最后一次部署是 2026-12-13 的 `5b17d5d`。

**2026-12-20，`4e91f00`（`log-v2`）**：分析换成带逐击识别的版本，失败规则改了几处：

- 完美弹开打空 Boss 躯干，不算狼被打崩；
- 狼自己用道具的代价不算失败；
- 雷反按 Boss 血量比例判定；
- 格挡时被削血打死，应对记为格挡；
- 夜叉糖的扣血判定修正；
- 录像对齐读到狼血条的末端。

服务器上的影响只有那 3 次假失败；页面没变。

**2026-12-22，`b329e58`（逐击上网站）**：

- **单场报告**：
  - 时间线每招下面列出每一下；扣血的那一下链接到对应的失败；
  - 每条失败写“来自：某招 第 n 下”；
  - 新增“每一下”表：几下、关联失败、应对、结果。
- **汇总**：每个 Boss 下面有同样的表。
- **谁看得到什么**：测试者只看到游戏判定的应对和每一下的结果，推断和待核的那几下合成“其他”；管理员看得到全部，推断的标“推断”。
- **旧战斗**：显示“暂无逐击分析”。服务器上的 28 场都重新分析过了，目前没有旧战斗。

**没变的**：

- 辅助程序还是 0.4.0；
- 上传录像那条线（v5）照旧；
- `main` 和 `v4.0.0` 只含 12-20 的分析部分，逐击的数据库、接口和页面还没发布。

## 5. 风险和已知局限（按影响排）

1. **正式测量从没达标**。上线依据是开发者的决定加日常回归。
2. **推断的应对没有可靠的准确率**。第三轮诊断样本盲标一致 27/30（区间 74%–97%），只是开发者自己的 6 场，不能推到服务器上全部 825 下推断（占 2055 下的 40%）。测试者看到的“其他”也因此很多。
3. **“躲开”和“没碰到”本来就难分**。日志里两者都是没接触；在跑也记“没有动作”。M7 把推断的躲开算作成功，以后如果对外给化解率，这里最容易被质疑。
4. **按防御证据有两处没解释清楚**。这两处只作诊断，M7 第一版不给时机建议。
   - 53 下弹开，从按下到碰到超出了“0.2 秒加一帧”的窗口，最多超 34 毫秒；
   - 34 下格挡没有按键记录，其中 31 下最近一个事件是松开。
5. **同帧补按和护身符存档**。
   - 补按靠狼扣的架势判，按每场校准；判不了的记待核（服务器上 2 下）。
   - 带着护身符（没交给九郎）的玩家格挡不掉血，只能靠架势判；测试者的护身符存档没有单独验证过。
6. **新 Boss、新测试者**。动作表里没有的狼动画出现在某一下附近时，网站把那一下记成待核；离 Boss 攻击远的未知动画，只有研究用的核对工具 `m8_settlement` 会整场列出来，网站和日常回归都不列。测试者A 的日志第一次读进来时有 54 种这样的动画，后来按规则补全了。
7. **两张表的口径差**。按招表的“打中你”是 M6 的口径（失败落在出招时间里），逐击表的“关联失败”是逐击的口径。本机 3739 次出招里只差 1 次：巴流投技的摔投伤害到得太晚。
8. **覆盖范围**。只有辅助程序记下的战斗，复兴 mod 不支持。
9. **隐私和清理**。测试者日志的本机副本，以及由它算出的统计文件，要在 2027-02-17 前删掉。
10. **还没发布**。逐击部分只在 dev 和测试服务器上，要等下一个 4.x 版本才进 `main`。

## 6. 请重点看的问题

1. **漏项**：`plan_m8.md` 第 1–32 条和 `plan_m8_product.md` 第 1–6 项里，有没有没交付的？
2. **权限边界**：除了报告、汇总和管理员接口，还有没有别的路径能让非管理员拿到推断或待核的应对，比如日志下载、片段、导出？现有覆盖见 `backend/tests/test_companion.py`、`test_admin.py`、`test_user_isolation.py`。
3. **回退**：迁移只加东西，可以降级；每次部署前都有数据库备份。回退方案够不够？
4. **发布**：逐击和 M7 交接什么时候进 `main`，下一个 4.x 版本要不要等 M7 第一版？
5. **按防御的两处异常**（第 5 节第 4 条）：第一版先不处理，可以接受吗？如果要查，先查哪一处？
6. **测试者的护身符存档**（第 5 节第 5 条）：要不要在第二批测试者开始前专门验证一次？
7. **新动画的处理流程**：测试者日志里出现动作表没有的狼动画时，现在靠人工补表。要不要把它变成日常回归的固定检查项？

## 7. M7 计划草案（2026-12-25 已定，见 `plan_m7.md` 第 6 节）

全文见 [`plan_m7.md`](../plan_m7.md)。

**目标**：用 M6 的次数、M8 的逐击和规则 `m7-e-v1`，对每个 Boss 给出讲得清的练习建议：先练哪几招、通常在哪一下出事、那一下你在做什么，再附上招式表里开发者审过的应对文字。每句话都只由能查到的数字组成，不打分，程序不自己编应对方法。

**第一版不做**：

- 不给测试者看；
- 不讲按防御的时机；
- 不判断应对对不对；
- 不改识别；
- 上传的录像不出建议。

**步骤**：

1. 规则挪进分析包（只用标准库），研究工具和后端共用同一份实现；
2. 后端现算，接口只对管理员开放；
3. 建议的排序规则和中英文措辞，由开发者逐句审；
4. 两个汇总页各加“练习建议（仅管理员）”；
5. 开发者在真实战斗上逐条看建议；
6. 部署：只换代码，不迁移、不重新分析。

**要定的**（推荐的选项在前）：

| # | 问题 | 推荐 | 其他 |
|---|---|---|---|
| D1 | 在哪一层算 | 后端打开页面时现算，API 镜像带上分析包里只用标准库的 `gamelog` | 分析时算好存进库，要迁移，每次改规则都要重新分析 |
| D2 | 怎么排 | 按失手次数，只排能给化解率的招，次数相同时化解率低的在前 | 按化解率最低；按死亡次数 |
| D3 | 每个 Boss 几条 | 3 条 | 5 条；不设上限 |
| D4 | 每条写什么 | 只写达到门槛的事实：次数、化解率和各档；集中位置；起因那一下的应对（标判定或推断）；招式表的应对文字 | 加格挡占比；加死亡次数 |
| D5 | 用哪些战斗 | 全部有逐击分析的战斗，写明覆盖几场 | 最近 N 场；全部和最近对比 |
| D6 | 放在哪 | 只放开发者自己的汇总页和管理员看用户的汇总页 | 单场报告也放；单独一页 |
| D7 | 怎么验收 | 开发者审规则、措辞，并在真实数据上逐条看，数字可复算；不做盲测 | 开发者先盲写自己的练习重点，再和程序的对照 |

## 8. Codex 复核之后（2026-12-25）

Codex 复核了这份文档。它的反馈由开发者转来，不在仓库里。Claude Code 做了只读核实，只用公开节选、合成数据和测试库：Codex 提的四项重点都成立。

**核实结果**

1. **非管理员收到了附加字段**：游戏判定的那一下会带上附加字段。公开节选 68 下游戏判定里，63 下带着按防御的时机；樱舞那一下带着 `tool=1103` 和 `flags=["art"]`。页面不显示，也没有跨用户，但违反了产品计划第 3.1 节“由后端决定发不发”。
2. **日常回归漏比字段**：不比较补按依据、接触时间、按键时间、刀和射击，也不存这一下属于哪一招、`tool`、举刀动画和窗口。单改其中任何一项，都报 0 处差异。
3. **管理员逐击表混算**：待核的应对和确定的混在一起。依据分类接口里有，表格没显示。
4. **夜叉戮糖的条件太宽**：代码只要求架势上限下降，计划写的是减半；合成帧里 420→419 也被算作糖的代价。没有实战例子。

**你定的**（2026-12-25）

1. 死亡盖住判定的那一下（`died`）改成待核；樱舞反雷（`art`）保留游戏判定。
2. 逐击表要不要做“应对 × 结果”：看过两种做法的例子后，2026-12-26 改定为测试者看**结果条**（接住、没碰到你、碰到没掉血、打中你四种），应对分布和“应对 × 结果”只给管理员，在每一招的“细节”里（`feature/m8-strike-bars`）。
3. 逐击和交接不等 M7，先发布；发布前先演练回退。
4. 第二批测试者开始前，专项验证护身符存档、同帧补按，以及合格弹开不足 5 次的战斗。2026-12-26 补充：同帧补按肉眼分不出成没成功，所以你每打完一场，Claude Code 用 `repress_report.py`（`feature/repress-report`）马上告诉你这场每一次同帧补按的时间、招式和游戏怎么结算的，以游戏的数字为准，你对着录像核对时间和招式对得上；其他要看录像标的几下，等你标完再给结果，保持盲标。
5. 34 下无按键记录的格挡现在查，结果见下。
6. 发布前必修的两项现在做，在 `feature/m8-release-fixes`。
7. M7 的 D1–D7 按推荐定，D2、D4、D7 采纳 Codex 的补充，见 [`plan_m7.md`](../plan_m7.md)。

**34 下无按键记录的格挡**（本机 80 场，2026-12-25）

- **31 下：收刀刚开始。** 狼在被打中前 0–216 毫秒开始了收刀动画（中位 50 毫秒），游戏仍判格挡，说明收刀动画开头刀还举着。分析一遇到收刀就不再往回找举刀，所以找不到。之前那次举刀：首次举刀 16、再举刀 10、连按 5。
- **3 下：刀一直举着超过 10 秒。** 最后一次举刀在 14.6–17.4 秒前，超出了往回找的上限。
- **影响**：应对本身（格挡）都对，只缺按键证据，不影响 M8 的计数，也不影响 M7 第一版。要不要改 `press_before()`（收刀开始后很短时间内仍算举着；一直举着时不设 10 秒上限），留到做时机诊断时再定。

## 9. 参考（固定在 `3a34659`）

- **计划和结果**：
  - [`plan_m8.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/research/failure_attribution/plan_m8.md)
  - [`results_m8.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/research/failure_attribution/results_m8.md)
  - [`plan_m8_product.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/research/failure_attribution/plan_m8_product.md)
  - [`m7_handover.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/research/failure_attribution/m7_handover.md)
  - [`plan_m7.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/research/failure_attribution/plan_m7.md)
- **分析**：
  - [`responses.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/analysis/sekiro_analysis/gamelog/responses.py)
  - [`fights.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/analysis/sekiro_analysis/gamelog/fights.py)
  - [`attribution.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/analysis/sekiro_analysis/gamelog/attribution.py)
  - [`tables/`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/tree/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/analysis/sekiro_analysis/gamelog/tables)
- **后端**：
  - [`models.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/backend/app/db/models.py)
  - [迁移 `7c2e5a9d4b16`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/backend/alembic/versions/7c2e5a9d4b16_add_fight_hits.py)
  - [`companion_service.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/backend/app/services/companion_service.py)
  - [`jobs.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/backend/app/worker/jobs.py)
- **网页**：
  - [`FightReportPage.tsx`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/frontend/src/pages/FightReportPage.tsx)
  - [`MoveHitsTable.tsx`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/frontend/src/components/MoveHitsTable.tsx)
  - [`hits.ts`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/frontend/src/utils/hits.ts)
- **研究工具**：
  - [`regress_hits.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/research/game_state/regress_hits.py)
  - [`m7_rules.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/research/game_state/m7_rules.py)
  - [`occurrence_outcomes.py`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/research/game_state/occurrence_outcomes.py)
- **项目说明**：[`CLAUDE.md`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/blob/3a34659a1b9caeb5f776ea3bdc81b87c5b9b62e4/CLAUDE.md)，第 3、38、40、41、53 节
