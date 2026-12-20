# A2 第一轮交接 · 巴流弦一郎 3004 只读空跑

2026-12-20 · Codex 开发，Claude Code 独立审查，负责人实机操作并决定是否进入下一阶段。

## 本轮交付

| 项目 | 版本或范围 |
| --- | --- |
| 基线 | `dev` 的 `28361fb7a54a47d36cb6bbbc657f2605d1005c6e` |
| 分支 | `feature/agent-a2-dry-run`，未合并 |
| 待审代码 | `c33bd4b3e415eee85b7a632e20f94440dad1480b`，后续提交仅补充文档 |
| 目标 | 复战巴流实体 `1120830`，站立、近距离、锁定，动画 `3004` 第 1、2 击 |
| 授权 | 离线、自动测试、实机只读空跑。玩家全程操作 |
| 本轮未授权 | 实际发键、安装驱动、读取物理按键、写入游戏、合并 `dev` |
| 仍待验证 | 负责人两批历史开发日志、Windows 实机空跑、真实接触分布和普通格挡恢复机制 |

仅在独立工作目录审查。保持受测版本、参数和原始日志不变，找到问题请先记录证据。禁止使用 M8 正式盲测集。原始会话、录像、生成文件及本机路径均留在负责人电脑上。

## 1. 获取固定版本

在本机仓库根目录用 PowerShell 执行。下面的命令保留正在进行的本地工作。若已在对应干净版本，可跳过创建工作目录。

```powershell
git status --short --branch
git fetch origin feature/agent-a2-dry-run
if ($LASTEXITCODE -ne 0) { throw "fetch failed" }
$tip = (git rev-parse FETCH_HEAD).Trim()
$code = "c33bd4b3e415eee85b7a632e20f94440dad1480b"
$base = "28361fb7a54a47d36cb6bbbc657f2605d1005c6e"
git merge-base --is-ancestor $code $tip
if ($LASTEXITCODE -ne 0) { throw "unexpected code revision" }
git diff --name-status $code $tip
git diff --quiet $code $tip -- . ':(exclude)research/sekiro_agent/*.md'
if ($LASTEXITCODE -ne 0) { throw "code moved after the recorded revision" }
$review = Join-Path $env:TEMP ("SekiroReview-" + [guid]::NewGuid().ToString("N"))
git worktree add --detach "$review" $tip
if ($LASTEXITCODE -ne 0) { throw "worktree creation failed" }
Set-Location "$review"
git rev-parse HEAD
git diff --stat $base HEAD
git status --short
```

核对负责人发来的最终提交和 `$tip`。如果只有文档变化，代码测试和空跑使用这个带文档的提交，并记录完整 SHA。若另有代码提交，先明确待审版本，不混合两个版本的测试结果。

## 2. 审查顺序

| 文件 | 要独立核实的行为 |
| --- | --- |
| [threats.py](threats.py) | `pending()` 只返回快照。A0 的事件次序、取消和去重保持不变 |
| [wolf_state.py](wolf_state.py) | 从新写入识别起始动作。面部叠加层、同动作重播和 `299060` 不应制造第二个动作 |
| [deflect.py](deflect.py) | 检查接触估计、最早和最晚按下、反应时钟、普通格挡后的恢复与无可行区间 |
| [dry_run.py](dry_run.py) | 从 candidate 开始，每个推进样本重算。新旧播放不串联。任何未来帧和 M8 结果都不能参与当前决策 |
| [arbiter.py](arbiter.py) | 唯一批准点。一次威胁最多一个虚拟按下，配对一次松开。停止只能撤销未来动作 |
| [a2.py](a2.py) | 界定离线和实时来源，复用 A1 读取器，核对录制、计时、终止、回放和版本信息 |
| [evaluation.py](evaluation.py) | M8 在决策结束后运行，逐击匹配要求双方唯一。遗漏、歧义和无接触均保留 |
| [tests/test_a2.py](tests/test_a2.py) | 尝试写出未覆盖的反例。临时测试放仓库外，报告最早分歧帧 |

### 需要主动挑战的假设

1. 近距离暂取双方三维距离不超过 3 个游戏单位。用当前动画进度按 1 倍速预测，接触区间从判定起点延伸到后 2 个游戏帧。验证贴身、稍远、停顿和中断时是否失效。判定开始时间绝不能补成缺失的接触样本。
2. 默认 `Profile` 的延迟取 2–4 个游戏帧，余量 1 帧，短按 3 帧，松开间隔 2 帧。每帧均指 1/60 秒。它们构成一组未校准的模拟参数，无法推断设备延迟或真实弹开率。首轮保持默认值，60/120 Hz 共用同一个配置。
3. 普通站立候选暂限动画 300–303 和 600–603。检查是否过窄，尤其是玩家先攻后回防、已经举刀、输入层覆盖主动作的情况。观察到玩家举刀可能阻止虚拟按下，应如实报告跳过原因。
4. 小、中力度弹开才允许推断保护。第二刀还取决于玩家真实触发的第一刀反馈。看到 `299060` 或重举后不再补一次。普通格挡后只在观察到恢复时尝试重新安排。一次直接重举样本不足以推导固定 216 ms 规则。
5. A0 可能在变招后数帧才确认取消。A2 不在没有进度的新样本上补发。验证同动画快速重启、失焦、失锁、读取卡顿以及第一刀打空后的行为。已虚拟按下的历史必须保留。
6. 空跑中 `sim_up` 记录虚拟定时器的理想到期时刻或更早的撤销时刻。它不测量操作系统的释放延迟。异常退出测试只覆盖软件模拟状态。真实急停与实体设备测试仍须单独授权。

## 3. 自动验证

使用能运行仓库现有测试的 Python 环境，项目根目录下执行。

```powershell
python -m pytest -q research/sekiro_agent/tests
python -m research.sekiro_agent.replay --log backend/tests/data/tomoe_mortal_blade.csv.gz --lead-ms 100 --check-prefixes
$root = Join-Path $env:LOCALAPPDATA ("SekiroA2-" + [guid]::NewGuid().ToString("N"))
python -m research.sekiro_agent.a2 replay --log backend/tests/data/tomoe_mortal_blade.csv.gz --out "$root\fixture"
```

| Codex 运行结果 | 核对值 |
| --- | --- |
| 测试环境 | Linux，Python 3.12.16。按 GitHub 文件哈希核对的 Agent 源码、依赖表和样本。未实测 Windows |
| 测试 | 134 项通过，包含原有 76 项和新增 58 项 |
| 固定样本 SHA-256 | `857b6a70f35a03c9041175fdcb13d9c9e35caf4e45d149efaabdf90c9786ee62` |
| A0 全样本 | 1,200 帧，13 个候选、11 个预警、11 个到达、2 个取消，1,200 个前缀全部一致 |
| A2 仅 3004 | 两个候选、15 条决策记录、两次取消，0 次模拟按下，0 次发送。此样本没有完整 3004 |
| A2 完整二连 | 合成记录覆盖双虚拟按下、保护，以及玩家先重举时跳过等分支。真实两刀空跑尚待本机核验 |

A2 固定样本另做了全部 1,200 个前缀的独立检查，共 19 条在线记录。可用以下方式复跑。只比在线事件，不比较输入结束时的结算。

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
print(len(groups), len(full))
'@ | python -
```

## 4. 私人开发日志回放

仅使用已有的开发记录。先核对文件和所属会话，保留输入 SHA-256。把已核实的 12 月 9 日开发日志路径赋给 `$dec09`，12 月 20 日 A1 的原始 `session_*.csv` 路径赋给 `$dec20`。同一批含多个文件时分别运行，使用新的空输出目录。

```powershell
python -m research.sekiro_agent.a2 replay --log "$dec09" --out "$root\dec09"
python -m research.sekiro_agent.a2 replay --log "$dec20" --out "$root\dec20"
Get-Content -Raw "$root\dec20\report.json" | ConvertFrom-Json | Select-Object coverage,counts,stop,simulated_then_reached
```

- 12 月 9 日开发记录中曾观察到五套完整二连。旧日志缺前台、观测年龄等字段时只能分析提议和拦截原因，禁止补造字段。
- 12 月 20 日 A1 会话曾出现两套完整、两套提前中断的二连。第一套为玩家先格挡后弹开，第二套为两刀全弹。核实按播放实例计数和取消记录，着重看两种第二刀路径。出现数量偏差时先定位首个分歧，不调参数凑数。
- 原日志没有物理按键时刻。玩家的举刀动画、自动重举、M8 接触和模拟按下必须分列。私人日志若不可访问，单独注明缺少哪些数据，继续其他审查。

## 5. Windows 只读空跑

只有在前述检查没有发现会影响录制或越权的问题时开始。负责人加载双难存档，狼出现在画面，关闭其他重复读取器。Claude 在仓库根目录执行下列第一条命令。负责人按平时的打法进行一场巴流单独复战，全程自己操作。战斗结束后在终端按 Ctrl+C 并等待报告完成，或退出游戏。再执行第二条命令。

```powershell
python -m research.sekiro_agent.a2 live --sample-hz 120 --out "$root\live"
python -m research.sekiro_agent.a2 check --out "$root\live"
```

`settings` 在实时采样后约每秒只读抽查一次。选与战斗同一加载段的稳定记录，分别报告 `charmless_active` 和 `demon_bell_active`。未知、读不到狼或冲突时不要补成自动核验。记录手感及卡顿，采样按实际 `timing.csv` 计算。旧日志回放不自动带入玩家口述的难度。

### 输出与验收

| 文件 | 关注内容 |
| --- | --- |
| `session.csv` | 实机原始观测，包含采样槽和仲裁前的观测年龄 |
| `timing.csv` | 实机单调时钟上的读取开始、结束与决策完成 |
| `trace.jsonl` | 按样本记录候选、每次重算、阻止原因、模拟按下与松开、到达、取消和未决 |
| `report.json` | 代码提交、参数、输入和决策哈希、难度快照、逐击匹配和未配对项 |

每次运行写到新目录。若命令失败或缺少报告，保留失败现场，禁止报告通过。检查 `replay_identical`、`stop` 和 `coverage`。锁停后本局继续记录，新的模拟批准须另开会话。`both_simulated` 仅表示同一次播放里两刀都出现模拟按下且攻击窗口到达。没有 3004、全部中断、部分模拟、完整模拟分别报告。

任何模拟重复、失效后仍批准、未归还、读未来、非零真实发送或把玩家结果计给 Agent 均须立即上报。只有确定性、时序、授权边界可以在本轮验收。真实弹反成功率始终为 null。

## 6. 独立审查回执

请用中文回复，引用文件、行号和最早分歧的采样编号。只返回必要摘要和最小脱敏证据。

| 项目 | 请填写 |
| --- | --- |
| 版本 | 实测 SHA、Python 版本、测试命令、结果、是否有未提交修改 |
| 回放 | 各输入标识、完整套数、中断套数、未决、模拟次数、拦截原因、M8 歧义或漏配 |
| 两刀样例 | 播放键、击次、预测接触区间、计划、虚拟按下和松开、玩家反应与接触、证据来源 |
| 实机 | 难度证据、实际频率、读取至决策 p50/p99/max、跳槽、卡顿、停止原因、回放一致性 |
| 问题 | P0 安全或因果性、P1 行为或统计、P2 可维护性。每项提供复现方法、影响和最小修复建议 |
| 结论 | 离线、历史回放、实机空跑分别给出通过、失败或证据不足，列出尚未覆盖的风险 |

提交回执后等待负责人决定下一步。未经另行授权不改分支、不合并、不启用任何真实控制。
