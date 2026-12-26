# A2.1 无设备执行器 · 第四轮实现交接

2026-12-23 · 实现与开发回归由 Codex 负责，独立复验交 Claude Code，最终验收由负责人决定。

> 归档说明（2026-12-25）　R4 已提交。下文保留当时的开发结果与待测项。后续 [Windows 修订复审](reviews/A2_1_R4_Claude.md) 判定不通过，后续处置见 [R5 交接](A2_1_R5_HANDOFF.md)。

**当时结论为 Linux 开发回归通过，阶段证据不完整。** 修复第三轮复验提出的 5 项 P0、5 项 P1、2 项 P2，保留三类明确限制。失焦后目标可能收不到松开，双停顿仍可超时，Windows 新版本的进程和浸泡数据仍待取得。停在 A2.1。

## 1. 版本和边界

- 基线为 `feature/agent-a2-dry-run` 的 `d69d0d862dcd84d2f67a7a6f9bd926838c2ce1fc`。R4 提交为 `82d299ef356d5ebbdbd413482ec11352fdbdcc6e`。旧版 [A2_1_HANDOFF.md](A2_1_HANDOFF.md)、第二轮报告和第三轮复验原文均保留。R5 将[第三轮复验原文](reviews/A2_1_R3_Codex.md)和当时的[四个核对文件](reviews/r4/)放入仓库。
- 只在 `research/sekiro_agent/` 修改模拟执行器、模拟台、检查器、测试和说明。没有真实输入后端。没有读取实体设备、操作游戏、安装驱动、录屏、训练、访问正式盲测集、改动 A0/A1/A2 策略或推送合并。
- 保留 120 Hz 槽、60 Hz 帧、持有时 2 槽挂死判定、3 槽对照。静默上限为 3 槽加 1 帧，约 41.667 ms。明确停止等事件为 2 帧，约 33.333 ms。本地释放期限取调用起点加持有时长再加 1 槽、调用起点加持有上限、授权结束三者最早值。清理角色也受该期限约束。仍提前 4 ms 接管。
- 新封存格式为 `a2.1-sim-v4`。留存的 v3 文件用原版本复查，不迁移或追改。R4 的 `check` 对旧版、文件损坏或证据不足返回非零。存储恢复保持人工决定。运行目录必须在仓库外。

## 2. 逐项处置

| 第三轮项 | 修改与复验依据 | 限制 |
|---|---|---|
| P0-1 异窗送达 | `simdevice.py` 在设备锁内检查前台和实例。失焦后禁止新按下。执行器的 manual 见证即使确认了松开，只要观察到失焦也撤权。关闸对照的异窗送达由 `verify` 判违规 | 已持有时仍会尝试清理。新窗口收据不能证明旧窗口已回中 |
| P0-2 停止与样本 | Agent 将停止、断连、取消和新样本同步到模拟端，转发前留存原批准。交付时核对样本和一次性批准。刷新读错、停止文件读错或单次观察到停止均锁存。故障标记本身不授权或撤权 | 这是新增的模拟端能力。真实路径没有这项保证 |
| P0-3 清理等锁 | `Cleaner.mark` 先排队。先隔断、终止、临时松开，死亡后最终松开，再尝试写持久标记。守护者在短期限内重试。未写入不计报警成功，ACTIVE 保持阻断 | 实钟测试覆盖文件互斥等待。设备管道和日志 I/O 仍可能阻塞 |
| P0-4 隔断和未知截止 | 隔断、撤销都查设备原事件和角色。隔断时记录是否仍可能持有，丢失 intent 也能清理。隔断失败时按确认死亡时刻加时钟容差和 1 槽排空，最后一次松开必须晚于该时刻。检查器重算 | 上界依赖有效批准至多 1 槽且接收端执行截止拒收 |
| P0-5 过期证据 | 免接管需本会话、本次按下后的独立设备 up、尝试号、批准、实例和明确的中立。只损坏 pressed 起调时刻时保留线路原文并读发送副本，推迟计划期限还需设备证据 | 设备和日志仍共用模拟时钟 |
| P1-1 静默与消息 | `executor.py` 发送前记录 xsend。监督核对生成原文、会话、代次、顺序和状态。离线按生成时刻与实际持有区间复算。两个超限反例分别为 48 和 51 ms，均被检出。无效消息不续命 | 同一实现提供输入日志，不能视为独立进度监控。读日志增加了 Windows 待测开销 |
| P1-2 回执复用 | `a2_1_audit.py` 逐个消费尝试，核对阶段、批准、角色、调用区间、设备事件和 receiver。确认不得跨到下一击。首个见证失败先撤权再补松 | 同一按下允许多个清理调用，每个调用须独立确认 |
| P1-3 缺证和停止配对 | 要求启动、终结、日志连续性和发送/接收证据。按序配对停止文件，重复编号不覆盖旧配对，孤立开始只算缺证。存储不可读时报警为未知 | 从存储确认的报警与从设备确认的松开分别统计 |
| P1-4 恢复 | 损坏身份、未知句柄和注册进程仍在时拒绝清理 ACTIVE。Windows 子进程先注册再下发配置。正常结案等两个子进程退出后才删除状态 | Linux 验证 flock。Windows 创建时间、拒绝访问、字节锁和 Job 待复验 |
| P1-5 命中 | 内部故障核对步骤，前台核对实际切换，进程终止保留请求与观察到死亡的记录。pending 等接受记录。pressed 要求 (0, 2] ms。check 重算格名和窗口，正常运行需一次送达 | 观测到死亡可能晚于实际死亡，保守计入未命中。pressed 单独列回执前后 |
| P2-1 部分启动 | 句柄逐个登记，第二次打开失败可回收第一个。服务线程和唤醒线程共用退出预算 | Linux 用替身和匿名管道，Windows 句柄趋势待测 |
| P2-2 断言和数字 | 修正 R3 的 new_sample 对照和非空清理次数。R4 从独立事件分别核对设备收到与进程确认。各组报告分母、种子和计时起点 | 旧 Windows 满载轮次、1.55/1.56 ms 与各 160 或合计 160 的歧义留在旧记录，缺原始证据不作裁决 |

## 3. 实际复跑

Debian 13 Linux x86_64，Python 3.12.16，pytest 9.2.0。设置 `PYTHONDONTWRITEBYTECODE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、`PYTEST_ADDOPTS="-p no:cacheprovider"`。测试临时数据在仓库外。

先把报告的原始反例写为 73 项测试，原版 67 失败、6 通过。实现后继续加测伪造进度、重复批准、日志缺失、错误句柄与边界时序，先看失败再修。最终固定 94 项。复制最终文件至仓库外，使用干净 d69d0d8 的源码及测试路径，得到 86 失败、8 通过。其中 1 项因旧服务没有 `DeviceClient.proof` 接口无法运行，85 项为断言失败或异常路径，不能视为 86 个独立缺陷。R4 新增测试 94 项通过。

```bash
python -m pytest -q research/sekiro_agent/tests -rs
A2_1_MATRIX_RUNS=100 python -m pytest -q research/sekiro_agent/tests/test_a2_1.py -k matrix
A2_1_MATRIX_RUNS=100 A2_1_HOLD_SILENT_SLOTS=3 python -m pytest -q research/sekiro_agent/tests/test_a2_1.py -k matrix
fixture=backend/tests/data/tomoe_mortal_blade.csv.gz
sha256sum "$fixture"
python -m research.sekiro_agent.replay --log "$fixture" --lead-ms 100 --check-prefixes
python -m research.sekiro_agent.a2 replay --log "$fixture" --out "$(mktemp -d)/a2"
sed -n '137,147p' research/sekiro_agent/A2_HANDOFF.md | python -
```

- 全量 563 通过、16 跳过。14 项进程测试及 R3 的 a4_d、c4_a 只在 Windows 执行。两组矩阵各 65 通过、52 未选择。全量中的默认矩阵与专门跑的矩阵不叠加计数。
- 固定样本 SHA-256 为 `857b6a70f35a03c9041175fdcb13d9c9e35caf4e45d149efaabdf90c9786ee62`。A0 候选、预警、抵达、取消为 13、11、11、2，1,200 前缀一致。A2 为 2 候选、15 决策、2 取消、0 模拟按下、0 发送。前缀脚本输出 `1200 19`。
- `reviews/r4/clock_probe.py` 用新目录和两个 StateStore，持锁触发模拟监督死亡。每版 5 次，从守护者 tick 入口至目标首次收到 up。旧版 50.394–52.490 ms，R4 为 0.111–0.161 ms。最终松开旧版 101.297–103.193 ms，R4 为 0.183–0.275 ms。释放互斥后旧版 0/5、R4 5/5 报警已写入。非 Windows 时延或尾部保证。

## 4. 逐次对照

`reviews/r4/recount4.py` 按固定随机序列重建场景，直接读取设备边沿和角色记录，再与 `verify` 对比。它与测试同用 World，属于开发复算。每组 65 格乘 100。核对关键计数和界限，不能替代外部独立复验。

| 指标 | 2 槽 | 3 槽 |
|---|---:|---:|
| 协议检查通过 / 命中 | 6500 / 6500 | 6500 / 6500 |
| 送达 / 故障时持有 | 4807 / 4400 | 4807 / 4400 |
| 有目标收据且按时回中并获确认 | 3607 | 3607 |
| 仅报警且仍有残留 | 1200 | 1200 |
| 本地超期 / 已取得松开收据的故障界限超期 | 0 / 0 | 0 / 0 |
| 原点停止拒收 / 代次撤销拒收 | 19 / 43 | 19 / 43 |
| 过期拒收（迟起调 + 慢到达） | 34（15 + 19） | 61（30 + 31） |
| 隔断拒收 | 81 | 69 |
| 执行器死亡 / 静默 / 本地接管判杀 | 900 / 845 / 314 | 900 / 796 / 333 |
| 已持有时外部冻结 / 内部挂死最慢回中，ms | 16.50 / 15.25 | 24.75 / 23.50 |
| 回中相对本地期限最小余量，ms | 3.833 | 3.833 |

**首个送达差异**在 `agent_stop/pending/i=22`。54.5 ms 停止信号，55 ms R3 仍送达，R4 以 stopped 拒收。逐次配对 4,826 → 4,807，减少的全部是停止 6 次和断连 13 次，反向新增 0。外部 pressed 共 1,300 次，1,020 次晚于 pressed 回执，161 次同刻，119 次在此之前。内部复查后停顿有 7 次在故障后才送达，从停顿计到回中最长 54.75 ms。按故障时已持有统计该组最长 4.5 ms。两个数字起点含义不同。

**报警分母**每组 1,600 次运行写了报警，其中 100 次监督死亡时尚未按下，300 次监督死亡已有按下且已确认松开，1,200 次失焦仅报警。四种失焦各 300 次，600 次系统侧仍按住，另 600 次系统侧已回中但目标仍按住。全组的 `pass` 表示按约定处理或如实报警。只有 `release_verified` 才计作按期确认。故障边界共 5,097 条，覆盖 4,597 次运行，500 次有双重边界。

## 5. Windows 和独立复验

要复查历史 R4，在独立的 `82d299e` 检出根目录运行 `python -B <R5检出>\research\sekiro_agent\reviews\r4\windows_r4.py`。脚本按 `sources.json` 核对源码，使用仓库外全新临时目录，依次执行以下命令，保存退出码和逐次检查记录。保留原始输出，不用补跑覆盖失败。Linux 只验证过脚本的目录枚举、离线检查与错误路径。

```powershell
$root = Join-Path $env:LOCALAPPDATA ("SekiroA21-" + [guid]::NewGuid().ToString("N"))
python -m pytest -q research/sekiro_agent/tests/test_a2_1_process.py --basetemp "$root\proc-tmp"
python -m pytest -q research/sekiro_agent/tests/test_a2_1_r3.py -k "a4_d or c4_a" --basetemp "$root\r3-tmp"
python -m pytest -q research/sekiro_agent/tests/test_a2_1_r4.py --basetemp "$root\r4-tmp"
python -m research.sekiro_agent.a2_1 sim --out "$root\sim" --state "$root\sim-state"
python -m research.sekiro_agent.a2_1 soak --out "$root\soak2" --runs 20
python -m research.sekiro_agent.a2_1 soak --out "$root\soak3" --runs 20 --hold-silent-slots 3 --only executor_ normal
foreach ($group in "sim","soak2","soak3") {
    Get-ChildItem (Join-Path $root $group) -Recurse -File -Filter result.json | ForEach-Object {
        python -m research.sekiro_agent.a2_1 check --out $_.DirectoryName
    }
}
```

期望分别为 1、1,200、240 个目录。每格 20 个不同编号，核对每份封存的格名、实际命中、阈值、判杀和原始事件。正常场景被终止单列为疑似误杀，其余判杀需根据故障位置和消息时刻复核。满载与空闲分目录保存。先看缺证、未命中和超期，再看统计。Windows 不继承旧成绩。

**准入意见**保留 2 槽。由 Claude Code 独立重构反例、复跑并审核新增模拟假设。负责人评估失焦只报警、双停顿无即时保证、角色令牌隔离、恢复和前台竞争。只有关键证据完整且无已证违规才可由负责人验收。本阶段没有提供实机授权。
