# A2 第三轮交接 · 巴流弦一郎 3004 只读空跑

2026-12-21 · **离线验收通过。待 Claude 在负责人电脑上核对三份原始数据。** 第二轮实机的三套 3004 都在第一刀前中断。采集和回放已有实机证据，完整二连的实时规划仍缺证据。

| 版本 | 核对值 |
| --- | --- |
| 基线 | `dev` 在复核时为 `28361fb7a54a47d36cb6bbbc657f2605d1005c6e`。分支 `feature/agent-a2-dry-run` 未合并 |
| 第二轮受审快照 | `828c3d821046f78c74b72c18140b81908e5ffc38`，代码 `91fa8a7d8861ac10ee20837ee62645848d2e489f`，两者只差 5 份文档 |
| 第三轮代码与测试 | [30bd70d](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/commit/30bd70d7121fa5a3ca1a8318f06a87f38dab5dab) · `30bd70d7121fa5a3ca1a8318f06a87f38dab5dab`，直接接在 `828c3d8` 后。下一笔仅更新交接等文档，第 4 节的 `$tip` 给出最终提交 |
| 范围 | 只改 `research/sekiro_agent/`。实体 `1120830`、近距离锁定、同次播放的两击。A0 事件和 A1 行为不变 |

只允许离线开发、自动测试和实机只读空跑。负责人操作游戏。禁止发键、读取实体按键、安装输入驱动、写游戏、录屏或训练。正式 Companion、`analysis/`、`backend/` 和 M8 正式盲测集保持原状。Claude 只审查，不改代码、不提交、不推送、不合并。原始日志、游戏文件及输出留在负责人本机。

**判读边界**　第一刀普通格挡仍算玩家该刀弹开失败。第二刀的计划依赖玩家第一刀的真实结果。`input="not_observed"`、`sent=0`、`agent_deflect_rate=null`。模拟按下、玩家弹开、回放一致都不能证明 Agent 自动弹反成功。

## 1. 独立核实与处理结果

先核对 GitHub 两个版本、共享文档和受审快照的 50 个文件，再跑原版 192 项测试。`828c3d8` 上补测试后，规划有 21 个用例失败，报告有 6 个用例失败，然后才修改实现。以下旧行号均指 `828c3d8`。本地仅复核代码、固定样本和合成数据。TAE、10 份开发记录、14 击逐击重算、两次历史回放和 Windows 数据均采用《Sekiro_A2_第二轮独立审查_Claude.md》及负责人给出的结果。

| 项目 | 独立核实及第三轮处理 |
| --- | --- |
| 接触说明，已修 | `evaluation.py:14` 和原交接第 179 行把不同时间混为一谈。按第 2 节更正报告和测试。未改任何配对、结算或提前量算法 |
| 格挡下限，保留 | `deflect.py:32` 原注释只覆盖首批观察。更新证据，`guard_reverse_min` 仍为 0.100 s。构造接触在反应后 0.120 s，仍因覆盖不足而拒绝 |
| 格挡上限与范围，已修 | `deflect.py:15`、`deflect.py:96`。旧版 `50120102` 在反应后 0.800 s 接触时无解，`50120105` 被排除。新版两者均可给 `guard_reverse`，最晚读入受引用 227 限制 |
| 中力度弹开，已修 | `deflect.py:105` 的旧保护集合排除了三个中力度反应。新版按 0.300 s 分支，保留完整覆盖、延迟和上次松开的限制 |
| `50130100`，已修 | `deflect.py:116` 的旧表没有此项。原保护段保留，补直接重举上限 0.700 s |
| Boss 在场采样，已修 | `a2.py:90` 只统计全程。新增 `sampling.boss_present`，沿用 A1 的在场定义，仅战后读取已落盘的两个 CSV。没有新增实时读取 |
| 旧目录兼容，已修 | `a2.py:207` 和 `a2.py:211` 会比较旧统计和报告文字。仅替换旧说明也会触发 `report differs from replay`。现按格式复算原决策，校验旧字段，并返回新增统计，见第 3 节 |

第二轮的 P1-1、P1-2 及 P2-2 至 P2-7 继续做回归。未发现新的 P0 或需要另改的在线缺陷。P2-1 的远距反例和 P2-3 的整局锁停均按负责人决定保留，未决项见第 6 节。

## 2. 时间、证据与反应表

### M8、游戏结算读数和 A0 窗口

`sim_lead_to_human_contact_s = M8 接触时刻 − 虚拟按下时刻`。`analysis/sekiro_analysis/gamelog/responses.py:765` 对该击的 `contacts` 取最早时间，无接触为 `None`。核对时按击列出 `kind`、`t` 和 `contact_s`，与架势或 HP 首次下降的游戏结算读数、A0 到达时刻分列。`42/1` 用到了掉血事件，不能把所有接触都当成狼反应动画开始。

| 14 击的差值 | 负责人逐击重算 |
| --- | --- |
| M8 接触减游戏结算读数 | **−0.4 至 34.2 ms**。10 击约 33 ms。12-09 的 96/2、126/1、126/2 共 3 击约 17 ms。12-20 的 42/1 是普通格挡，掉血时刻使差值约 0 ms |
| M8 接触减 A0 窗口到达 | **33–67 ms**。不统一减帧，不据此改接触预测 |

### 只改第二刀已核实的反应

时间均相对同一次反应起点，表内限制的是**游戏读到按键**的时刻。来源为第二轮回执第 5 节及负责人决定。引用 227 给直接重举窗口，228 给保护段，412 标记自动重举。

| 第一刀反应 | 允许的第二刀分支和读入边界 |
| --- | --- |
| 普通格挡 `50120100`、`50120101`、`50120102`、`50120104`、`50120105` | `guard_reverse`，0.100–0.9333 s。新增的 `50120105` 与 `50120100` TAE 相同，有一次直接出 `50203002` 的日志证据 |
| 普通格挡 `50120201`、`50120202` | `guard_reverse`，0.100–1.7667 s |
| `50120103`、`50120200`、`50120205` | 只有 TAE，缺反应中按键样本，继续排除 |
| `50120301`、`50120000` | 前者 227 到 1.7 s 才开始，后者出现过 `50203007` 惩罚，继续排除。其他未核实格挡也不规划 |
| 小力度弹开 `50130100`、`50130101`、`50130102` | 反应进度小于 0.300 s 用 `protected`。从 0.300 s 起用 `direct_repress`，上限依次为 0.700、0.800、0.700 s |
| 中力度弹开 `50130200`、`50130201`、`50130202` | 228 在 0–0.300 s，412 在 0.300 s，227 在 0–1.300 s。前段同小力度，直接重举从 0.300 s 到 1.300 s |

- 10 份开发记录共有 46 次普通格挡反应，期间 21 次按键中 20 次直接重举，1 次受罚，0 次 `299060`。`50120104` 在 0.033 s、`50120105` 在 0.067 s 已接受按键，放行反应的引用 227 从 0 s 生效。0.100 s 是保守下限。典型 3004 反应后约 0.400 s 接触，覆盖公式本身已要求读入约 0.250 s 以后。
- 198 次中力度弹开反应中有 59 次反应内按键，47 次出 `299060`、12 次出 `50203002`。只有弹开的 `protected` 才用 0.300 s 的自动重举覆盖第二刀，提前读入及覆盖都要满足余量。接近边界可能已无可行解，不能补按。普通格挡只计划一次直接重举，不假定保护或自动重举。
- 令 `s = 当前样本时间 − 当前反应进度`，接触为 `[L,H]`，延迟为 `[dmin,dmax]`，余量为 `m`。格挡和弹开后的直接重举都从读入起覆盖 0.200 s。若表中读入范围为 `[a,b]`，则虚拟按下须同时满足以下两式。

```text
earliest = max(H + m − 0.200 − dmin, s + a − dmin, 上次虚拟松开 + release_gap)
latest   = min(L − m − dmax, s + b − dmax)
```

无上次松开就忽略该项。已过期、交集为空或观察到玩家 `50203002`、`299060` 后不再规划。每击至多模拟一次按下。默认延迟 2–4 帧、接触 0–2 帧、余量 1 帧、按住 3 帧、间隔 2 帧、距离门限 3.0 均未改。每帧为 1/60 s，60 和 120 Hz 共用同一套未校准假设。

第一刀白名单仍为 30 个 ID。待机 `0`，转身 `10–11`，走跑起步、循环和停步 `100–103`、`200–203`、`300–303`、`400–403`、`500–503`、`600–603`，以及已开始收刀的 `50203010/11/12`。冲刺、出刀及收招、自己的刀被弹、义手、喝药、垫步、跳跃和空中攻击继续排除。第二刀一般恢复仍限停步。

## 3. 解读新报告和旧目录

`tomoe-3004-dry-v3` 的实机 `report.json` 保留原 `sampling.actual_hz`、`skipped_slots`、`read_to_decision_ms` 和 `snapshot_ms`。全程跳槽含首读之前的空槽。新增的 `sampling.boss_present` 与全程统计一起由 `check` 复算。`a2.py:102` 对齐 `session.csv` 和 `timing.csv` 的样本、槽位、时钟，`a2.py:120` 统计在场部分。快照和采样汇总不参与决策。

| 在场字段 | 复算口径 |
| --- | --- |
| `start_s`、`end_s` | 目标实体首次和最后一次被读到的 `t_sample_start` 减全程首读开始时间，单位秒。沿用 `shadow.py:572` 的实体筛选。出现目标 Boss 行就计入，即使动画环为空。同模型的其他实体不计 |
| `actual_hz` | 同 `shadow.py:589`，只取前后两次相邻采样都在场的间隔。间隔数除以这些间隔的总秒数。多次进出时不跨离场段。重复读取也计入 |
| `skipped_slots`、`skip_gaps` | 对上述相邻样本求 `本次 slot − 上次 slot − 1`。分别报告缺失槽位总数和出现缺口的间隔数 |
| `skipped_slots_after_snapshot` | 缺口前一次采样的 `snapshot_ms` 非空就累计该缺口中的全部缺失槽位。耗时恰为 0 也算快照 |
| `read_to_decision_ms` | 所有在场样本的 `1000 × (t_decide − t_sample_start)`，输出 `n`、`p50`、`p99`、`max`。包含单独出现的样本。无在场样本时 n 和跳槽数为 0，起止和耗时统计为 null。无有效间隔时频率为 null |

**对回执第 7 节的一点保留**　25 个跳槽中仅 1 个紧跟快照，足以描述时间上的相邻程度，不能单独排除快照影响。受审版 `a2.py:149` 先记录决策，`a2.py:156` 附近另测快照，`shadow.py:535` 在下次读取前调度。按上表逐个列出正缺口及前一个 `snapshot_ms` 可以复算相邻数，两个 CSV 无法分解所有停顿原因。合成测试 `test_boss_sampling_excludes_startup_and_absence_and_counts_slots_not_gaps` 还验证了 3 处缺口共 6 个槽位，其中 3 个紧跟快照。

- `check` 只读核验完整实机目录。v3 复算并比较两组统计，删改在场组会失败。v2 用第二轮反应表重放，验证原轨迹、计数、原全程统计、历史说明文字摘要和三个文件的哈希。旧版没有在场组，复算值只出现在 `check` 的返回结果中。旧报告原封保留，时间解释以第 2 节为准。
- `replay` 才对旧 CSV 使用第三轮规则。在新目录生成报告，不回写原目录。单个 CSV 不能提供完整实机计时，离线报告不生成 `sampling`。仅凭 v2 的 `replay_identical` 不能推断第三轮计划是否相同。
- `coverage_by_play` 按战斗、实体、播放、动画分组。任一刀未到达归 `not_reached_or_interrupted`。均到达时，按模拟 0、1、2 刀分别归 `reached_without_simulation`、`partial`、`both_simulated`。`lockout` 保留首次停机样本、原因、全部拦截项和停机后到达的击数，另列其中此前未模拟的击数。整局锁停不自动恢复。

## 4. 固定版本与离线复现

在仓库根目录用 PowerShell 核对负责人转发的最终 SHA，保留原工作区。已有对应的干净检出可以省去新建 worktree。

```powershell
git status --short --branch
git fetch origin feature/agent-a2-dry-run
if ($LASTEXITCODE -ne 0) { throw "fetch failed" }
$tip = (git rev-parse FETCH_HEAD).Trim()
$base = "828c3d821046f78c74b72c18140b81908e5ffc38"
$code = "30bd70d7121fa5a3ca1a8318f06a87f38dab5dab"
git merge-base --is-ancestor $base $code
if ($LASTEXITCODE -ne 0) { throw "unexpected round 2 revision" }
git merge-base --is-ancestor $code $tip
if ($LASTEXITCODE -ne 0) { throw "unexpected round 3 revision" }
git diff --quiet $code $tip -- . ':(exclude)research/sekiro_agent/*.md'
if ($LASTEXITCODE -ne 0) { throw "code moved after round 3" }
git diff --name-status $base $tip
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

| Codex 实测 | 结果 |
| --- | --- |
| 环境与文件 | Linux、Python 3.12.16、pytest 9.2.0。工作区为按 GitHub 文件哈希核对的子集，交接版本以 GitHub 提交为准。第三轮 6 个代码和测试文件逐个核对一致 |
| 全部 Agent 测试 | **214 项通过**。含 A0/A1 回归、无发键扫描、两端延迟、失效、玩家重举、无效动画环、锁停、假读取器及报告防篡改测试 |
| 固定样本 SHA-256 | `857b6a70f35a03c9041175fdcb13d9c9e35caf4e45d149efaabdf90c9786ee62` |
| A0 | 1,200 个样本，13 候选、11 预警、11 到达、2 取消、0 未决。1,200 个前缀一致 |
| A2 | 2 候选、15 决策、2 取消，0 次模拟按下，0 次发送。`no_reached_3004`，1 套中断。19 条在线记录，1,200 个前缀一致 |
| 跨版本合成目录 | 先用 `828c3d8` 生成 5 份 v2 目录，再用第三轮 `check` 全部通过，20 个文件哈希未变。第三轮另做 `replay`，中断、`50130101`、`50120101` 三组逐条一致。`50120105`、`50130201` 两组首个分歧都在样本 49，第二刀从排除变为等待计划，整套模拟按下各由 1 次变为 2 次 |

A2 前缀只比较在线输出，排除输入结束时才生成的结算。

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

合成复现可单跑以下测试。`test_reference_227_caps_latest_read_including_worst_delay` 让反应进度等于上限减 0.100 s，距接触还有 0.180 s，验证 `latest + delay_max` 恰好卡在上限。进度再前推 0.050 s 时无解。`test_deflect_switches_to_direct_at_protection_boundary` 验证 0.300 s 恰好切换为直接重举，也验证玩家先重举后停止规划。

```powershell
python -m pytest -q research/sekiro_agent/tests/test_a2.py -k "guard or deflect or reference_227 or repress or standing"
python -m pytest -q research/sekiro_agent/tests/test_a2_report.py
```

## 5. Claude 在负责人电脑上复跑三份数据

以下是第二轮实测基准及第三轮预期，**第三轮本机结果待填**。完整二连的第二刀只涉及小力度弹开或 `50120101` 格挡，新增规则没有命中这些记录。实机三套均被打断。预期三份数据的逐样本计划和模拟次数均不变。不要把计划行数、出过计划的击数和模拟按下数混在一起。

把 `$dec09`、`$dec20` 分别指向原始开发日志和 A1 会话 CSV，`$live2` 指向第二轮 A2 实机目录。先核对完整哈希、采样数和原 Profile，下列回放命令对应默认 Profile。保留旧目录和字段原状。

```powershell
Get-FileHash -Algorithm SHA256 -Path $dec09,$dec20
Get-ChildItem -File "$live2" | Get-FileHash -Algorithm SHA256
python -m research.sekiro_agent.a2 check --out "$live2"
Get-ChildItem -File "$live2" | Get-FileHash -Algorithm SHA256
python -m research.sekiro_agent.a2 replay --log "$dec09" --out "$root\dec09"
python -m research.sekiro_agent.a2 replay --log "$dec20" --out "$root\dec20"
python -m research.sekiro_agent.a2 replay --log "$live2\session.csv" --out "$root\live-replay"
foreach ($name in "dec09","dec20","live-replay") {
    $r = Get-Content -Encoding UTF8 -Raw "$root\$name\report.json" | ConvertFrom-Json
    $r | Select-Object samples,counts,coverage_by_play,lockout,m8_unmatched,sent,agent_deflect_rate | ConvertTo-Json -Depth 5
    $r.hits | Select-Object key,result,first_plan,sim_down,sim_up,alignment,player_deflect_success,reasons,blocked | ConvertTo-Json -Depth 5
}
```

| 数据 | 回放应见的计划、模拟与配对 |
| --- | --- |
| 12-09，SHA-256 前缀 `8a1a1ed0`，109,496 样本 | 9 套，4 中断、5 到达但未模拟。10 击到达、8 取消、0 未决，M8 唯一配对 10/10。旧日志无前台和观测年龄，所有计划被 `focus`、`age` 拦截，**0 次模拟按下** |
| 12-09 五套完整二连 | 第一刀 16 在 s87186、126 在 s103053 起有 `standing`，126 的 s103048 距离 3.3，s103091 已过期。60、94 为 `own_attack`，96 为 `prosthetic`，均无第一刀计划。五个第二刀均为 `protected`，后转 `observed_repress` |
| 12-20，SHA-256 前缀 `455f18d2`，21,877 样本 | 4 套，2 中断、1 到达但未模拟、1 部分模拟，M8 唯一配对 4/4。101 和 136 约 0.233 s 取消。**仅 67/1 有 1 次模拟按下** |
| 12-20 播放 42 | 42/1 从 `own_attack` 转 `raised`，玩家普通格挡，`player_deflect_success=false`。42/2 在 s8312 的 `50120101` 出 `guard_reverse`，目标 69.575 s。s8338 读到玩家 `50203002`，转 `observed_repress`，没有第二刀模拟。分列预测接触 69.709–69.742 s、结算读数 69.7251 s、M8 接触 69.758 s |
| 12-20 播放 67 | 67/1 `standing` 虚拟按下 94.2757 s，松开 94.3257 s。67/2 `protected` 目标 94.533 s，94.5253 s 已观察到玩家 `299060`，停止规划 |
| 12-21 第二轮 Windows 目录，29,736 样本 | v2 `check` 应有 67 条记录，`replay_identical=true`。17、83、135 分别约 0.550、0.250、0.117 s 取消。3 套均在第一刀之前中断，**0 计划、0 模拟按下**，`no_reached_3004`，M8 无该招击打、未配对 0。三份数据预期均无锁停，发送 0，Agent 成功率 null |

### Windows 目录的采样对照

比较新版 `check` 返回值和本机独立计算，允许展示精度差异。旧版 `report.json` 本身不会新增字段。核对第 2 加载段的 95 次快照均为 `charmless_active=true`、`demon_bell_active=true`，不要用读盘或未稳定记录判难度。

| 口径 | 时段、频率与槽位 | 从开始读取到决策，单位 ms |
| --- | --- | --- |
| 全程 | 约 250.7 s，118.63 Hz，343 个跳槽，其中 283 个在启动后前 30 s。250 次难度快照 | n=29,736，p50 0.408，p99 1.483，max 约 33.6 |
| 目标 Boss 在场 | 约 105.5–200.7 s，119.74 Hz，25 个跳槽分 22 处，1 个跳槽紧跟快照 | p50 约 0.59，p99 约 1.94，max 约 12.1。回执未给精确 n，请从 CSV 独立计数，回填 n 和精确起止时刻 |

### 定位第一个分歧

将 `$old09` 和 `$old20` 指向第二轮相同输入的回放输出目录。若未保留，在 `828c3d8` 独立检出中对两个原 CSV 分别运行同一 `a2 replay`，输出到新的仓库外目录。按原顺序比较在线记录，忽略依赖会话结束原因的 `final`，另查最终松开、取消与未决。以下脚本同时统计有计划的决策行、有计划的击数和虚拟按下次数，遇差异打印第一对不同记录及最早样本。

```powershell
@'
import json, sys
from itertools import zip_longest
from pathlib import Path

def online(directory):
    with (Path(directory) / "trace.jsonl").open(encoding="utf-8") as f:
        return [r for r in map(json.loads, f) if not r.get("final")]

for old, new in zip(sys.argv[1::2], sys.argv[2::2], strict=True):
    left, right = online(old), online(new)
    for path, rows in ((old, left), (new, right)):
        plans = [r for r in rows if r.get("plan")]
        print(path, "plan rows", len(plans), "planned hits", len({tuple(r["key"]) for r in plans}),
              "virtual downs", sum(r["kind"] == "sim_down" for r in rows))
    for i, (a, b) in enumerate(zip_longest(left, right)):
        if a != b:
            print("first differing sample", min(r["sample"] for r in (a, b) if r is not None),
                  "record", i, "old", a, "new", b)
            raise SystemExit(1)
    print("online records match", len(left))
'@ | python - "$old09" "$root\dec09" "$old20" "$root\dec20" "$live2" "$root\live-replay"
```

如有变化，先报告首个分歧的 `sample`、`slot`、播放键、狼动画与进度、新写入、计划区间、拦截和虚拟边沿，再核对原始样本。统计有差异时先找第一个在场标志、相邻槽差、快照标记或计时值不同的样本。沿用第二轮 12-09 的 7 个和 12-20 的 24 个截断点，重点核对 s8313、s8336、s8337 和首次分歧前后。保留反例，不调参对齐总数。

## 6. 未修、补查和负责人待决

1. **Claude 本机补查。** 分别给离线、12-09、12-20、旧实机目录标注通过、失败或证据不足。附实测 SHA、环境、首个分歧或逐条一致证据、两组采样统计、难度和脱敏结果。若发现重复批准、未来信息、失效后补批、未松开、真实发送或错误归功，立即停止并上报。
2. **目前保留。** 早于 0.033 s 的普通格挡接受情况和未放行反应仍缺证据。距离大于 2 的样本只有 12-09 播放 126 两击，距离 2.19 和 2.22，均在判定起点后第 3 帧结算。保留 0–2 帧假设及距离门限，明确它无法覆盖这两个反例。请仅在已有开发记录和 TAE 中补查其他距离、反应和排除动作的可取消窗口。M8 `responses.py` 的注释和逻辑留给负责人另行决定。
3. **负责人决定是否再打一次只读空跑。** 三份原始记录的复核无需新开游戏。若另打一局，目标是观察完整 3004，使用仓库外新目录并按 [README](README.md) 运行 `live`、`check`。由负责人全程操作，分开报告计划、拦截、模拟和玩家结果。对跳槽原因如需额外测量，先确定验证方法。第二轮三套中断无法验证实机完整规划。
4. **后续授权。** 输入延迟、最短按住和再按间隔仍未校准。控制、训练与合并均未开展。跨路线保留报告版本、代码版本和来源。历史记录缺少同步画面、真实收帧时刻和实体操作，不能事后补齐。B 线专门采集前再定同步方案与授权，本轮不增加采集。
