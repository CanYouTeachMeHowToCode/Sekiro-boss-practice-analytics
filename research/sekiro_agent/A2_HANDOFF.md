# A2 第二轮交接 · 巴流弦一郎 3004 只读空跑

2026-12-20 · Codex 离线修复和自测，Claude Code 独立复核，负责人操作游戏、决定后续授权。

**离线回归通过，等待第二轮私人日志复跑与 Windows 只读空跑。** 第一刀的普通格挡仍算玩家这次弹开失败。第二刀的规划依赖玩家第一刀的实际结果。两次虚拟按下、玩家弹开、回放一致均无法证明 Agent 自动弹反成功。

| 对象 | 核对值 |
| --- | --- |
| 已合并基线 | `dev` 的 `28361fb7a54a47d36cb6bbbc657f2605d1005c6e` |
| 第一轮 | 代码 `c33bd4b3e415eee85b7a632e20f94440dad1480b`，受审快照 `f19b7ef4997d3ba61c8c39e62f2a04ebfd019a78`，相差 5 份文档 |
| 第二轮待审代码 | [`91fa8a7`](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/commit/91fa8a7d8861ac10ee20837ee62645848d2e489f) · `91fa8a7d8861ac10ee20837ee62645848d2e489f`。本交接随下一笔纯文档提交发布，最终 SHA 用下方 `$tip` 核实 |
| 分支与范围 | `feature/agent-a2-dry-run`，未合并。实体 `1120830`、动画 `3004`、同次两击、近距离锁定。只改 `research/sekiro_agent/` 下的 A2、测试和文档 |
| 授权 | 离线、自动测试、实机只读空跑。禁止发键、安装输入驱动、读取实体按键、写游戏、录屏或训练。保持正式 Companion、`analysis/`、`backend/`、M8 盲测集和 `dev` 不动。Claude 不提交、不推送、不合并 |

## 1. 独立复核与处理清单

已在第一轮快照上复现两项 P1 和可离线复现的 P2。先运行新增的失败测试，再改实现。下表第一轮行号属于 `f19b7ef`，第二轮行号属于 `91fa8a7`。原始日志、TAE 时间和附录 A、B 的数字来自负责人提供的《Sekiro_A2_第一轮独立审查_Claude.md》，本轮未在负责人电脑上重测。

| 项目 | 第一轮证据 | 第二轮处理与边界 |
| --- | --- | --- |
| P1-1 已修 | `wolf_state.py:31–38`、`deflect.py:107–108`。合成序列中 `0/203/401` 各 47 次第一刀决策均为 `busy`。`responses.py:143` 的收刀集合还漏了 `50203011` | `wolf_state.py:10–42` 单列 A2 白名单。30 个允许 ID 均能出 `standing`。表中 71 个名称含 Sprint 的 ID 均未出第一刀计划。五类排除原因见下节 |
| P1-2 已修 | `deflect.py:96–99` 和 `tests/test_a2.py:88–91`。`sequence(GUARD)` 只有第一刀模拟，第二刀 23 次 `guard_recovery`，另 1 次 `await_first` | `deflect.py:92–103,134–151` 限 6 个格挡反应。只允许一次直接重举的模拟按下。用反应中玩家重举、无按键 0.600 s 后收刀两条序列替换 8 帧后回到 300 的假设 |
| P2-1 仅补证据 | `deflect.py:17–24,75–76` 的接触假设未覆盖部分远端样本 | 14 击以首次读到架势或 HP 下降为结算。判定开始后第 1、2、3 帧分别 10、2、2 击。第 3 帧两击均为 12-09 播放 126，距离 2.19、2.22。超过 2 个单位仅 n=2。按负责人决定保留原参数，不能把 0–2 帧当作全距离事实 |
| P2-2 已修 | `evaluation.py:79–84` 只给最高覆盖等级，提前量未标时钟 | `evaluation.py:9–18,34–50,114–129` 增加按套计数、玩家依赖与接触时钟说明。第一刀普通格挡唯一配对时记录 `player_deflect_success=false`。Agent 成功率仍为 null |
| P2-3 保持整局锁停，已补报告 | `dry_run.py:135–137` 在已出现无拦截提议后遇检查失败会锁停 | `evaluation.py:65–83` 记录首次锁停样本、原因、所有失败检查、后续到达及其中未模拟的击数。继续采样，不自动恢复 |
| P2-4 已修 | `dry_run.py:105–107` 抛错。只改在线路径仍会在战后 `analysis/sekiro_analysis/gamelog/chains.py:237` 把 NaN 转成整数时报错 | `dry_run.py:105–114,128,148–149` 与 `a2.py:61–82` 跳过目标时间无效的动画环、按样本计数，保留原始输入和时钟。已进入保护性锁停条件时照常虚拟松开。战后只在自动清理的临时 CSV 中将对应 Boss 的 `raw` 留空，报告列出样本号。缺口附近的 M8 配对需人工检查 |
| P2-5 已修 | `tests/test_shadow.py:163` 漏扫 `game_status.py`。在内存中给文件文本加禁止符号，原测试未报警 | 扫描 Agent 模块、两个 Windows 读取器和已导入的本地分析依赖。回归测试对两个读取器及 `fights.py`、`responses.py` 注入文本标记，均能检出。只改测试，静态扫描不代替独立审查 |
| P2-6 已修，实机待验 | `a2.py:107–112,168–170` 缺等待和耗时统计。`sekiro_state.py:90–120` 对游戏未运行、访问失败均用 `SystemExit` | `a2.py:90–118,139–167,193–237` 只在游戏未运行时每 3 s 重试，打不开进程、模块或版本不符则退出。按实测时钟汇总采样、决策和快照，`check` 复算。假读取器已测，Windows 表现待核 |
| P2-7 已修 | `deflect.py:94–95,116–117` 无引用 227 上界。构造反应已过 0.820 s、距窗口还有 0.200 s，旧版仍给计划 | `deflect.py:17–18,104–118,140–144` 对 `50130101/50130102` 限 0.800/0.700 s。`50130100` 仅保留已有保护段。未核实的中力度弹开暂不规划。普通格挡 `50120201/50120202` 按 P1-2 单独处理 |
| 第 6 节 未改，待负责人决定 | `analysis/sekiro_analysis/gamelog/responses.py:128` 的格挡保护注释与附录 B 不一致 | 由负责人决定是否另开 M8 复核。A2 不假设普通格挡产生 `299060`，未修改共享定义 |

### 白名单、窗口与证据

- 第一刀允许待机 `0`、转身 `10–11`、走起步/循环/停止 `100–103/200–203/300–303`、跑起步/循环/停止 `400–403/500–503/600–603`，以及已开始收刀的 `50203010/11/12`。附录 A 的 373 次标准举刀里，移动共 298 次，含原白名单 35 次。其余方向来自同族扩展。另有收刀后再按 22 次、受罚 0 次。新范围只用于第一刀，保留原第二刀一般恢复的停步条件。
- 冲刺举刀 `50203001` 缺验证。喝药、出刀收招、自己的刀被弹、义手、垫步分别记录 `item`、`own_attack`、`own_attack_deflected`、`prosthetic`、`step`。取得各自动画可取消窗口前不放行。
- 附录 B 的 22 次普通格挡里，反应中再按的 9 次均直接出 `50203002`，最早 0.100 s。22 次均未见 `299060`。7 次无按键收刀在 0.600–0.801 s。TAE 的 `50120100/50120101` 引用 227 覆盖 0–0.9333 s。按负责人决定，游戏读到的下限统一用新增 `guard_reverse_min=0.100`，这两个反应上限取 0.9333 s，其余有日志证据的 `50120102/50120104/50120201/50120202` 取 0.600 s。这个保守上限不覆盖附录 B 的 0.717 s 样本。没有证据的格挡不规划。单次重举的时间差不能当作输入延迟。
- 令 `s = 当前采样时间 − 狼当前同一反应的动画进度`，预测接触区间为 `[L,H]`，延迟为 `[dmin,dmax]`，余量为 `m`。`guard_reverse` 和 `direct_repress` 共享下列公式，窗口从游戏读到按键起持续 0.200 s。`[a,b]` 是相对反应起点的可读区间。弹开后直接重举取 `a=0.300`，其余界限见上表。

```text
earliest = max(H + m − 0.200 − dmin, s + a − dmin, 上次虚拟松开 + release_gap)
latest   = min(L − m − dmax, s + b − dmax)
```

首次没有上次松开时忽略该项。交集为空或已迟到则不按。每个推进样本重算，仲裁器对每击至多批准一次。观察到玩家 `50203002` 或 `299060` 后不再给这次第二刀补计划。保护段 `protected` 仅用于已允许的小力度弹开，与格挡直接重举分开。

除新增下限外，`Profile` 保持延迟 2–4 帧、接触 0–2 帧、余量 1 帧、按住 3 帧、间隔 2 帧、距离门限 3.0。每帧为 1/60 s。60 和 120 Hz 共用一套假设，输入时延尚未校准。

## 2. 固定版本并复现离线验收

在负责人仓库根目录用 PowerShell 操作。若当前就是对应的干净检出，可省去新建 worktree。保留其他工作。对照负责人转发的最终 SHA，如有额外实现变更先停下核对版本。

```powershell
git status --short --branch
git fetch origin feature/agent-a2-dry-run
if ($LASTEXITCODE -ne 0) { throw "fetch failed" }
$tip = (git rev-parse FETCH_HEAD).Trim()
$first = "f19b7ef4997d3ba61c8c39e62f2a04ebfd019a78"
$code = "91fa8a7d8861ac10ee20837ee62645848d2e489f"
git merge-base --is-ancestor $first $code
if ($LASTEXITCODE -ne 0) { throw "unexpected round 1 revision" }
git merge-base --is-ancestor $code $tip
if ($LASTEXITCODE -ne 0) { throw "unexpected round 2 revision" }
git diff --quiet $code $tip -- . ':(exclude)research/sekiro_agent/*.md'
if ($LASTEXITCODE -ne 0) { throw "code moved after round 2" }
git diff --name-status $first $tip
$review = Join-Path $env:TEMP ("SekiroReview-" + [guid]::NewGuid().ToString("N"))
git worktree add --detach "$review" $tip
if ($LASTEXITCODE -ne 0) { throw "worktree creation failed" }
Set-Location "$review"
git rev-parse HEAD
git status --short --branch
```

在该检出根目录运行，使用已有的 Python 与 pytest 环境。每条命令成功后再继续，每次运行选择新输出目录。

```powershell
$fixture = "backend/tests/data/tomoe_mortal_blade.csv.gz"
$root = Join-Path $env:LOCALAPPDATA ("SekiroA2-" + [guid]::NewGuid().ToString("N"))
Get-FileHash -Algorithm SHA256 $fixture
python -m pytest -q research/sekiro_agent/tests
python -m research.sekiro_agent.replay --log $fixture --lead-ms 100 --check-prefixes
python -m research.sekiro_agent.a2 replay --log $fixture --out "$root\fixture"
```

| Codex 本轮实跑 | 结果 |
| --- | --- |
| 环境和来源 | Linux，Python 3.12.16，pytest 9.2.0。按 GitHub blob SHA 核对第一轮 49 个文件，包含 Agent、两份读取器、分析依赖、表和样本。第二轮代码提交 8 个文件与测试工作区逐一核对。工作区为文件子集，本地 Git 快照号不用作交接版本 |
| 全部 Agent 测试 | 第一轮原样 134 项通过，第二轮 192 项通过。`tests/test_a2.py` 覆盖计划，`tests/test_a2_report.py` 覆盖统计、损坏输入、假读取器与计时，`tests/test_shadow.py` 补扫描 |
| 固定样本 SHA-256 | `857b6a70f35a03c9041175fdcb13d9c9e35caf4e45d149efaabdf90c9786ee62` |
| A0 | 1,200 个样本，13 候选、11 预警、11 到达、2 取消、0 未决，1,200 个前缀一致。未改 A0 或 A1 运行代码 |
| A2 | 2 候选、15 决策、2 取消，0 次模拟按下，0 次发送。`no_reached_3004`，按套为 1 套中断，其余为零。19 条在线记录，1,200 个前缀一致。该样本不能验证完整二连 |

单独验证 A2 所有前缀，仅比较在线记录。输入结束的结算不参与。

```powershell
@'
from research.sekiro_agent import a2
from research.sekiro_agent.dry_run import DryRun
groups = list(a2.batches("backend/tests/data/tomoe_mortal_blade.csv.gz"))
def causal(groups):
    run = DryRun()
    return [r for g in groups for r in run.step(g)[0]]
full = causal(groups)
for k in range(1, len(groups) + 1):
    assert causal(groups[:k]) == [r for r in full if r["sample"] < k], k
assert (len(groups), len(full)) == (1200, 19)
print(len(groups), len(full))
'@ | python -
```

最小复现用合成序列。下面的编号从 0 起，均为本轮离线结果。完整测试还覆盖自定义下限、最慢读入越过上界、无可行解、重复采样、失焦和被中断。

```powershell
@'
import sys
sys.path.insert(0, "research/sekiro_agent/tests")
import test_a2 as T
for anim in (0, 203, 401, 1200, 50203001):
    ds = T.of(T.run(T.sequence(initial=anim, frames=48)), "decision")
    print(anim, sorted({d["plan"]["branch"] for d in ds if d["plan"]}))
for after in (None, (61, (50203002,)), (55, (T.GUARD, 299060)), (85, (50203010,))):
    trace = T.run(T.sequence(T.GUARD, frames=90, after=after))
    plans = [d for d in T.of(trace, "decision") if d["key"][-1] == 2 and d["plan"]]
    assert plans and all(d["plan"]["branch"] == "guard_reverse" for d in plans)
    offsets = [d["plan"]["earliest"] + T.Profile().delay_min - (d["t"] - d["wolf_elapsed"]) for d in plans]
    assert min(offsets) >= T.Profile().guard_reverse_min - 1e-9
    print(after, plans[0]["sample"], plans[-1]["sample"], round(min(offsets), 4),
          [(r["sample"], r["reason"]) for r in T.of(trace, "sim_down")])
'@ | python -
```

- `0/203/401` 第一刀均有 `standing`，`1200/50203001` 均无。默认格挡样本 49 开始有计划，最早可读下界约为反应后 0.250 s，由本例接触区间决定。0.100 s 只是下限。
- 无玩家重举时第二刀模拟按下在样本 64，仅一次。玩家在 61 重举或 55 出保护层时，最后一次提议分别在 60 或 54，第二刀无模拟按下。无按键收刀出现在 85，距格挡起点 36 帧。
- `test_corrupt_time_while_held_keeps_raw_capture_and_checks` 在样本 41、42 注入时间无效的合成动画环。应看到 2 个被拦截样本、41 锁停并提前虚拟松开，随后两击仍到达。原始 CSV 保留原始读数，回放、报告与 `check` 均完成。

## 3. Claude 在负责人电脑上复跑

以下为第一轮审查回执的基准和第二轮预测。**第二轮真实套数、计划数、模拟次数和锁停情况均待核。** 只使用原开发记录，核对完整哈希并在本机留档。把 `$dec09`、`$dec20` 分别设为已确认的开发日志和 A1 原始 `session_*.csv`，不补造字段，不改参数，不使用 M8 正式盲测集。

```powershell
Get-FileHash -Algorithm SHA256 -Path $dec09,$dec20
python -m research.sekiro_agent.a2 replay --log "$dec09" --out "$root\dec09"
python -m research.sekiro_agent.a2 replay --log "$dec20" --out "$root\dec20"
foreach ($name in "dec09","dec20") {
    $r = Get-Content -Encoding UTF8 -Raw "$root\$name\report.json" | ConvertFrom-Json
    $r | Select-Object samples,counts,coverage_by_play,lockout,m8_masked_boss_samples,sent,agent_deflect_rate | ConvertTo-Json -Depth 5
    $r.hits | Select-Object key,result,@{n='first_branch';e={$_.first_plan.branch}},sim_down,sim_up,alignment,player_deflect_success,reasons,blocked | ConvertTo-Json -Depth 5
}
```

| 输入或播放 | 应核对的变化 |
| --- | --- |
| 12-09，SHA-256 前缀 `8a1a1ed0`，109,496 样本 | 基准为 5 套完整、4 套中断，10 到达、8 取消、0 未决，M8 唯一配对 10/10。预期 `coverage_by_play` 为 4 套中断、5 套到达但未模拟，其他为 0 |
| 12-09 五套完整的第一刀 | 第一轮 0/5 出计划。现在应开始看到 `standing`，重点找 `401` 和 `203`。分别列出播放 16、60、94、96、126 的首个计划样本或未出原因。若整段只有出刀收招、义手或已经举刀，仍可能没有计划。不要硬设 5/5 |
| 12-09 第二刀 | 核验玩家弹开后的 `protected` 和玩家 `299060` 后的 `observed_repress`。旧日志缺前台与观测年龄，`focus` 和 `age` 仍拦截所有计划，两刀合计 0 次模拟按下。请再核对播放 126 两击的结算帧、距离与 M8 反应起点 |
| 12-20，SHA-256 前缀 `455f18d2`，21,877 样本，120 Hz | 基准为 2 套完整、2 套中断，4 到达、4 取消、0 未决，M8 唯一配对 4/4。首轮仅 67/1 有模拟按下。先核对按套统计，再看每击，勿把预期当作实测 |
| 42/1 与 42/2 | 第一刀 `50300110` 应细分为 `own_attack`，玩家普通格挡仍算失败。第二刀在 `50120101` 期间应由 `guard_recovery` 变为 `guard_reverse` 提议。若玩家先重举 `50203002`，随即停止提议。列出首个计划、可读区间和首次观察重举的样本。不能要求产生第二刀模拟按下 |
| 67/1 与 67/2 | 第一刀对照首轮 `standing` 模拟时刻 94.2757 s。第二刀对照 `protected` 目标 94.533 s 和读取 `299060` 的 94.525 s。若顺序不变，第二刀仍应被玩家先行重举阻止 |
| 101、136 | 预期仍在约 0.233 s 取消，归入中断。检查 `own_attack` 等细分原因。若出现锁停，报告首次触发与后续到达，不据此修改门限 |

沿用第一轮 12-20 的 21 个截断点，并在新增首个计划、玩家重举或锁停处补查前缀。若与原记录有分歧，附最早样本、播放键、狼基础动画与新写入、计划分支、检查结果。将预测接触、虚拟边沿、结算读数和 M8 反应起点分列。切勿用动画反推实体按键时刻。

## 4. Windows 只读空跑

确认前述检查无安全或采集阻塞后，用新的仓库外目录。只开一个读取器，负责人自行加载 1.06 双难存档、锁定并正常打一局巴流单独复战。可在游戏启动前验证等待。结束后在终端按 Ctrl+C 等待写完报告，或退出游戏。禁止由 Agent 操作游戏。

```powershell
python -m research.sekiro_agent.a2 live --sample-hz 120 --out "$root\live"
python -m research.sekiro_agent.a2 check --out "$root\live"
```

| 证据 | 核查口径 |
| --- | --- |
| `session.csv` 与 `trace.jsonl` | 原始观测、`slot`、仲裁前 `age_ms`、计划、拒绝、虚拟按下与松开、到达与取消。真实发送恒为 0，所有记录 `sent=false`。无物理键记录 |
| `timing.csv` 与 `report.json.sampling` | 实际频率用读取间隔数除以首末开始时间差。跳槽数含首读前的空槽。`read_to_decision_ms` 从读取开始到决策完成。`snapshot_ms` 单独测量决策后每秒一次的难度快照。两者报 n、p50、p99、max。对照快照后一个样本的跳槽，检查是否有周期性卡顿 |
| `settings` | 选同一加载段狼已稳定时的 `charmless_active` 和 `demon_bell_active`，各自注明自动核验、玩家确认或未知。冲突、空白或读不到狼时不可声称自动核验 |
| `coverage_by_play` | 按战斗、实体、播放、动画分组。任一刀未到达归 `not_reached_or_interrupted`，逐击 `unresolved` 仍保留。两刀均到达时按模拟 0、1、2 刀归 `reached_without_simulation`、`partial`、`both_simulated`。有多类时 `coverage=mixed`，无候选时四类全 0 |
| `lockout` | 无锁停时为 null。锁停时记录从 0 起的 `sample`、首个 `reason` 和全部 `blocked`。`reached_after_stop` 仅数该样本之后到达的 3004 击次，`unsimulated_reached_after_stop` 再排除锁停前已模拟的击次。两数均不预测能否获批。正常结束原因单看 `end` |
| `hits` 与 `m8_unmatched` | 检查双向唯一配对、漏配、歧义。`sim_lead_to_human_contact_s` 是 M8 接触时刻减虚拟按下。审查 14 击中，狼反应动画开始比结算读数晚 33–50 ms，约 2–3 游戏帧。无接触时不填，不统一减帧 |
| `check` | v2 复算记录、计数、锁停和采样统计，校验会话、轨迹及计时文件哈希。旧 v1 空跑用原版 `check`，已有 CSV 仍可用新版 `replay`。`replay_identical` 只能证明确定性 |

原始文件与 `check` 输出保留在本机，注明提交、记录来源、操作者和难度。空跑 `input="not_observed"`、`sent=0`、`agent_deflect_rate=null`。缺报告或验证失败时保留现场。未同步采集的视频、实际收帧时刻和实体操作无法事后补回，当前数据只供规则回归。以后专门采集前另行确定授权与同步方法，本轮不追加录制。

## 5. 交接回执与待决事项

1. Claude 分别给离线、12-09、12-20 和 Windows 空跑标明通过、失败或证据不足，附实测版本、环境、命令、样本数、每套结果、两刀示例、锁停、时序、难度及首个分歧。只给脱敏摘要，保持独立判断。发现真实发送、重复批准、未来信息、失效后补批、未松开或错误归功，立即停止并上报。
2. Claude 本机补查 `50130100`、中力度弹开和 4 个仅有日志支持的格挡反应的引用 227。首轮架构文档曾写中力度到 1.3 s，第二轮按负责人决定暂不采用。核对早于 0.100 s 的已有证据和上述远距两击。证据不够就保留未知，禁止为此监听或发送按键。
3. 留给负责人决定是否另查 M8 注释和实际依赖，是否在更多远距样本后改接触或距离参数，以及以后是否调整整局锁停。五类排除动作等 TAE 取消窗口明确后再评估。真实输入校准、控制、训练与合并均须另行授权，不属于本轮退出条件。
