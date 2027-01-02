# A2.1 第六轮修复与独立复验交接

2026-12-26 · Codex 实现和 Linux 开发回归 · Claude Code 原生 Windows 独立复验 · 负责人决定验收

**停在 A2.1，尚缺 R6 原生 Windows 安全证据。** [R5 独立复审原文](reviews/A2_1_R5_Claude.md)的不通过和证据不完整结论保留。9 次监督者死亡后本地超期和 5 次复查越期分别处理，不以设备拒收、报警或新版模拟结果抵销。

## 1. 基线和第 0 步

GitHub 按分支名读取 `CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics` 的 `feature/agent-a2-dry-run`，返回 [R5](https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/commit/b5450ca51ab95441801122a8b751e4ae7ed397d9)。本地稀疏检出同分支、无 origin，HEAD 为 `b5450ca51ab95441801122a8b751e4ae7ed397d9`，唯一父 R4 为 `82d299ef356d5ebbdbd413482ec11352fdbdcc6e`。根树 `afe783a2580c5a8c863f3fee2c1b5ce3617ded5b`，Agent 树 `da5d2bb7a520206230d8aa13f252bd8e7bd0fa05`。R6 只在本地以 R5 为唯一父提交，不推送、不合并。

只改 `research/sekiro_agent/`。仅使用内存、模拟设备、固定离线夹具和仓库外临时目录。未接入真实后端、输入设备、游戏、驱动、录屏、训练或 M8 正式盲测集。A0/A1/A2 策略、旧报告和 Windows R5 脚本未改。

### 1.1 只读复核顺序与退出码

先核 GitHub，再从指定原路径读两份附件。以下为实际命令，变量缩写如下。Git、哈希、脚本审阅、两个辅助脚本和额外的路径与缺证断言均退出 0。逐目录子命令退出码单列。

```bash
B=/workspace/scratch/5d2c272105b9
W=/workspace/scratch/056eda2ef10e
A=research/sekiro_agent
export ROOT=$B/A21-implementation H=$B/P1C-preflight.oKUuUFXE
export F=$B/upload/Sekiro_A2.1_第五轮独立复审_Claude.md
export Z=$B/upload/Sekiro_A2_1_R5_P1C_12.zip
export PYTHONDONTWRITEBYTECODE=1
cd "$ROOT"
git --no-optional-locks status --porcelain=v1 -b
git log -1 --format='%H %P %T'
git rev-parse HEAD:$A
git remote -v
sha256sum "$Z" "$F" $H/*.py
cat $H/{verify_p1c,time_table}.py
set -o pipefail
cd "$W"
mkdir -m 700 preflight && cd preflight
python -B "$H/verify_p1c.py" | tee verify.txt
python -B "$H/time_table.py" | tee time.txt
# verify_p1c.py 在 ROOT 下对表中每个 run 单独执行
# python -B -m research.sekiro_agent.a2_1 check --out <绝对 run 目录>
cd "$ROOT"
git status --porcelain
```

- 开始和结束时跟踪、未跟踪变化均为空。先核脚本再审阅执行。`verify_p1c.py` 为 `d1cce00ffce8995a96bc8133f4b10224a60216c16d38a51907bd5ad88a6b8c39`，`time_table.py` 为 `b5c2912cf45624b9c2af8c7abaae5e9d294f052cea97a1c8e4f859ead8969d65`。
- 复审原件 27,313 字节，SHA-256 `9fe0fd10dae63b32181a72656dfc0e3d2dda48dd0ddba42de954bfa991381072`。第 0 步完成后才执行 `cp "$F" "$A/reviews/A2_1_R5_Claude.md"`，退出 0。归档按原字节，以提交后 Git blob 再核。
- ZIP 205,304 字节，SHA-256 `9fbd7f443897641a66ce265c8e77b98d176a3d5230becd2902ed238a5111b9b8`。仅在全新外部目录展开，文件 0400、目录 0500。91 个唯一路径、CRC 91/91、无额外项。根层 version.json、commands.json、load.json、summary.json、checks_p1c.jsonl、INDEX.md、SHA256SUMS.txt；每份 result.json 及 agent、faults、supervisor、executor、guardian、device 六个 jsonl。清单排除自身，90/90 精确覆盖且匹配。结束后重哈希不变。
- version 的 head/base 为 R5/R4，LF 源文件哈希 37/37。12/12 为 `a2.1-sim-v5`、`expect=["normal",null]`、`process_run=true`，原始日志 72/72 匹配封存 SHA-256。12 条 checks 与 Windows 首跑根 `Sekiro-A21-R5-gcjjh2v7` 下原编号结果路径逐字一一对应，另用 `python -B -` 检查全路径集合、返回码和缺证集合。
- 每份 CLI 均退出 **1**，原判 **incomplete**、violations 为空，与首跑所有 CLI 字段相同。下表 K 代表 `normal_unexpected_kill`，K+ 另有 `fault_missed` 与 `normal_press_missing`，共 8 份。归档以外的原件、ZIP 内容、私有日志、原始输出和临时脚本全部留在仓库外。

### 1.2 逐份计时复算

编号 `2/3` 代表 `load2/normal/3/run`，其余同理。单位 ms。12/12 均为 `executor_silent` 且 kill 前无执行器 exit。xsend 列为日志行 t 至 kill.t 的差和复审 §4.4 显示值。原值按 0.001 ms 对 INDEX.md 全部一致。3/15 与 3/69 保留 **1.4481、25.7486** 及约 **1.5、25.8** 的差别，先保留两位再取一位可复现，原报告舍入过程未知。

全程最大 cycle 逐条等于 checks 的 `worst_cycle.supervisor`。独立窗口仅按 `cycle.t ∈ [kill.t − (3S+F), kill.t + POLL_S]` 筛选，约为 −41.667 至 +2 ms。原报告窗口未确认。下表两列分别给出总耗时、最大阶段及主要嵌套项，**阶段不可相加**。无记录不等于耗时为零。P 为 core_poll，T 为 executor_tail，X 为 handle_executor，A 为 handle_agent，J 为 journal，R 为 recv_agent，Dvc 为 device，Sfile 为 stop_file。

|编号|缺证|xsend / 复审|全程 cycle 与阶段|终止附近 cycle 与阶段|复审 cycle|
|---|---|---:|---|---|---|
|2/3|K|28.7397 / 28.7|29.4761 P27.1411 T27.0290|29.4761 P27.1411 T27.0290|29.5|
|2/7|K|1.7324 / 1.7|18.1289 P16.2144 T16.1131|18.1289 P16.2144 T16.1131|18.1|
|2/79|K+|25.2517 / 25.3|13.1199 R0.2273|3.6240 P0.2026 Sfile0.1652|约 3.5|
|2/80|K|16.9202 / 16.9|11.9276 X10.4747 T9.9747|3.5588 P0.1593 Sfile0.0886|约 3.5|
|2/81|K+|0.0618 / 0.06|12.0862 X10.8114 T10.0674|3.5316 P1.3485 Dvc0.4551|约 3.5|
|2/96|K+|0.1721 / 0.17|40.4002 X38.6725 Dvc27.4888|无记录|无记录|
|3/15|K|1.4481 / 1.5|32.2413 A16.2259 J16.1562|32.2413 A16.2259 J16.1562|32.2|
|3/28|K+|7.5939 / 7.6|95.6514 X94.0606 Dvc82.2126|无记录|无记录或 5.5|
|3/48|K+|4.1359 / 4.1|28.3480 X27.1009 Dvc18.6877|无记录|无记录或 5.5|
|3/62|K+|4.5383 / 4.5|26.4352 X21.9646 T12.3095|26.4352 X21.9646 T12.3095|26.4|
|3/69|K+|25.7486 / 25.8|56.3860 X52.0453 J36.0166|5.4995 P0.1282 Sfile0.0841|无记录或 5.5|
|3/73|K+|3.3679 / 3.4|23.8411 X19.0384 T11.3706|23.8411 X19.0384 T11.3706|23.8|

## 2. P1-C 的安全影响

在只读副本上运行外部 `python -B p1.py`、`python -B edge_check.py`，均退出 0。将 kill.last_seen 与已核实 xmsg 的 min(mt, received)、执行器 xsend.msg、设备边沿、角色回执及锁停逐条关联。下表起点和 kill 为同机单调钟秒数，差值为 ms。H 表示 holding，I 表示 idle。两槽持有阈值 16.667 ms，三槽和空闲阈值均为 25 ms。

|编号|依据 status 序号与时间|kill.t|距依据|触发事实及发送、接收对照|
|---|---|---:|---:|---|
|2/3|H50 1209278.8658908|1209278.8974980|31.6072|轮询。51 在起点后 2.863 ms 写入，没有相应 xmsg。守护者先回中|
|2/7|H44 1209286.0791250|1209286.0975598|18.4348|已收 45，消息间隔 16.6977 超过两槽，触发判杀|
|2/79|I44 1209425.6796999|1209425.7049561|25.2562|轮询。kill 前无更新的 xsend，45 后收|
|2/80|H20 1209427.3696861|1209427.3866099|16.9238|轮询。21 在 kill 后才写入并被接收|
|2/81|I22 1209429.5934176|1209429.6187469|25.3293|轮询。23 在 kill 前写入，消息间隔 25.178，kill 后才收|
|2/96|I3 1209459.1464799|1209459.3888008|242.3209|已收 4，间隔 26.7288。5–29 已写，后收|
|3/15|I84 1210505.9721039|1210505.9997966|27.6927|已收 85，间隔 26.2386。此前已正常回中|
|3/28|I3 1210534.7792284|1210534.9480302|168.8018|已收 4，间隔 25.9210。5–19 已写，后收|
|3/48|I3 1210577.6252053|1210577.6804241|55.2188|已收 4，间隔 33.8241。5–6 已写，后收|
|3/62|I88 1210608.4517055|1210608.6944930|242.7875|已收 89，间隔 218.7208。90–91 已写，后收|
|3/69|I84 1210633.8335914|1210633.8593458|25.7544|轮询。kill 前无更新的 xsend，85 后收|
|3/73|I88 1210649.6809768|1210649.7360630|55.0862|已收 89，间隔 33.6357。90–91 已写，后收|

**能证明的部分。** 7 次是在处理到达的下一条消息时，发送端自身时间差已超过阈值，不能用队列中的更新抹掉这段静默。另 5 次为轮询。xsend 在写管道前记录，xmsg.received 是处理入口。对所有“已写，后收”或没有 xmsg 的消息，都无法判断 kill 当刻是否已到管道而未处理。没有 exit 也不能单独证明当时仍存活。若要证明积压，最小补证是对应序号的发送完成和接收端可读或入队时间，不需要重做历史判定。

**不能推出的因果。** 2/3、2/7、3/15、3/62、3/73 在窗口内确有 18–32 ms 的长轮次。后两次的周期结束于 kill 后，包含清理开销。2/96、3/28、3/48 的全程最大轮次也结束于 kill 后。仅由阶段总耗时无法区分磁盘、抢占和管道，更不能把 12 次都归因于监督者或执行器。

|有按下的编号|首次设备回中相对 kill（ms）|距 D 余量（ms）|回执与后续|
|---|---:|---:|---|
|2/3|−5.2040|29.0579|守护者定时救援，距有效进度 26.4032 ms。守护者、监督者各两次独立确认|
|2/7|+0.9599|9.3127|监督者两次确认，距静默起点 19.3947 ms|
|2/80|+2.7541|38.2756|执行器 lease 松开，距静默起点 19.6779 ms。调用与设备同一尝试号，但执行器未写完自身 release。监督者另两次独立确认|
|3/15|−35.0255|7.8916|执行器已确认，回中早于静默起点 7.3328 ms|

其余 8 份无按下调用。4 份各一次合法送达，10 次 up 均有独立设备受理、角色、尝试号和调用区间，9 份角色确认。2/80 不补造执行器确认，也不借用监督者回执。12 份末态双侧均松开、均锁停，封存内无跨期、错发、额外按下或自动恢复。**本批安全影响限于可证的保守退出**，原统计仍为满载正常格 12/200 不完整。未证明根因或所有未来误停都安全。

先在 R5 用虚拟时钟复现两槽、三槽下的发送间隔和延迟管道，均按原规则停下并按期回中。保留静默语义及先审原消息时刻的规则。仅为 N1 移除轮询时无条件预读，保留每条潜在有效消息的发送方原文核验和结束审计。未为降低误停率重排队列、延长静默期限或放宽正常格检查。

## 3. 逐项处置

|问题|实现与开发证据|限制和复验重点|
|---|---|---|
|N1 首次回中|Cleaner 先隔断，以同一设备的会话、角色和序号核对隔断快照，再对可能持有的键发送临时 up，之后才终止执行器并核对这次回执。守护者发现监督者死亡和监督者开始清理时，先在内存按实时时间记事件，延后刷写。18 项反例转绿|隔断阻止后续执行器按下，故确认后无需原子合并多个 IPC。隔断无证仍临时松开、报警、等死亡及旧批准过期再最终松开。接收端服务、锁、管道和调度仍有成本。Windows 必须逐次核时|
|N1 acting 与监督者|等待死亡或隔断未确认时仍看活动序号和期限。死亡且已隔断时直接进入最终清理。确认过的临时、最终松开使用不同尝试号。监督者死亡、守护者丢失、执行器死亡或静默、本地接管均有回归|已证明无持有者的历史尾部复查可以在退出时进行。故障前已在执行的日志写入、消息真实性校验或 OS 调度仍可能推迟发现，不能视为硬实时|
|N2 心跳|按实际唤醒读一次新样本，跨过的槽不补发。下次最早在上次实际发送完成一槽以后，包括批准发送。15.625 ms 粒度、持续晚 2.5/5 ms、模拟 GIL 争用及尾部停摆均验证。R5 的 0、5、6 槽序列仍成立|节奏可能变慢，未延长批准、租约或挂死阈值。发送完成不证明接收。批准超时后不重试，已进入 IPC 的请求仍按实际结果记账|
|N3 过期起调|比较时的同一读钟作为 t_check。首次调用前再以 t_call 核期限，过期写 check、abandon、drop(expired)，不退预算。复查中和复查后越界 17 µs 均未起调|已进入设备的阻塞调用保留原起点和设备 late 保护。`check_after_deadline` 等离线判定不变|
|N4 pending|只在待按试验开启通知。执行器写完 accept 后通过现有模拟设备连接发布含批准号和接受时刻的 accepted，试验台从内存找同一批准。不再循环开文件。注入标记保留原时刻，终止调用后才刷该批日志|仍为 6 ms，未扩大任何窗口。记录接受到终止调用、独立生效与句柄死亡。内存信号不给许可，也不能单独证明命中。Windows 是否有足够时间仍待实测|
|N5 cycle|守护者复用 LoopTrace，记录 wait、poll、recv、watch、target、rescue、journal、journal_emit、cleanup_start、cleanup_progress 及前一轮写入成本。虚拟查询停 12 ms 可定位|没有新增逐阶段文件写入。只记录实际执行的阶段，嵌套不可相加。被终止的最后一轮可能缺失|
|P1-C|见 §2。保留判停和缺证原判，已去掉与救援无关的每轮日志尾预读|只证实这批运行的安全结果，降低误停率和调度寻优后移|

### 3.1 首次松开的边界

- `S=1/120 s`，`F=1/60 s`。D 仍取 `min(t_call + hold_s + S, t_call + hold_cap_s, valid_until)`。明确停止上限 2F，静默上限 3S+F。监督者提前 6.5 ms，守护者提前 6 ms。两槽为准，三槽仅对照。
- 设备锁只更新状态、内存序列和写入队列。专用写线程顺序落盘、逐行刷写，封存前排空。写入失败不能当作成功封存。测试让刷写线程被阻塞，隔断和松开仍完成。若试验台本身被杀，尚未落盘的尾部可能丢失，必须按缺证处理。
- 监督者判定已经到期的清理先于停止文件查询。对收到的真实消息仍要求逐条匹配发送日志，不能为速度接受伪造进度。守护者仍保留同锁检查序号、隔断和救援。acting 等待中第一次松开失败时，活动键仍触发定时救援。已完成回中后，即使等待死亡或最终取证受阻，D 的首次回中事实仍可由接收端独立核查。
- 区分首次回中、角色确认和报警。设备时间为准，锁停、报警、同步、玩家操作都不能替代 Agent 的释放回执。转交后仍需复核每个尝试自己的目标实例、角色、序号、调用区间与受理，不能用后一次成功追认前一次。失焦、接管、急停、专用键、一次授权、命中预算、首次缺证撤权、目标和前台验证、重复拒收及停止后不自动恢复的原约束不变。

### 3.2 封存与心跳

新增字段升至 `a2.1-sim-v6`，v5 只用 R5 检查。meta.heartbeat 包括起止时间、发送完成时刻、相邻间隔、最大间隔、首尾间隔和跳槽数。跳槽按从锚点到结束实际跨过的槽（含第一个）减成功发送数，不再依赖最后一次成功的 sample。100 ms 仅用于识别试验台长间隔，不参与安全决策。无发送、长间隔、批准未发、批准超时或封存健康证据缺失分别检查。meta.approval_requests 记录请求、成功发送、耗时和超时。另在 faults 日志封存摘要，检查时核对并重算。

`approval_not_sent` 及 `approval_timeout` 单列，不计通过。保留原始 missed 和缺证，汇总中 raw_missed 含所有落空，missed 排除试验台错误，harness_error 独立计数，不能用后者冲掉违规。停止发心跳的注入、连接结束及试验结束各按实际发送期记账。

## 4. 先红后绿

第 0 步后、归档前用 `cp -a "$ROOT" "$W/red"` 建立隔离检出。只复制新反例文件到该副本，原实现与旧测试不动。以下 git 命令均为 0，HEAD 为 R5，差异为空，状态只列新文件。反例文件前后 SHA-256 同为 `57d7f7b50b4871057022b46cad0cd659e23ecfa9ccf22b3beb37714f11a86d10`。

```bash
cp "$ROOT/$A/tests/test_a2_1_r6.py" "$W/red/$A/tests/"
cd "$W/red"
git rev-parse HEAD
git diff --exit-code HEAD
git status --porcelain
python -m pytest -q "$A/tests/test_a2_1_r6.py" --tb=short
```

|组|R5 失败|R5 通过|R6 通过|要点|
|---|---:|---:|---:|---|
|N1|18|0|18|监督者在 56、80、97、104.5 ms 终止，计划松开 105 ms。每个时点读日志分别延迟 20 ms、200 ms 或抛错。另测四种监督者路径、日志刷写与终止顺序、acting 救援|
|N2|6|0|6|四种晚醒、末尾停摆、批准超时|
|N3|2|0|2|复查与起调间的两个越界点|
|N4|3|0|3|三个角色均不冷读，批准延迟不变|
|N5|1|0|1|R5 缺分项计时接口，属接口缺失|
|P1-C|0|3|3|原保守停止对照，未把它当修复前失效|
|合计|30|3|33|R5 退出 1，R6 该组全绿|

其余 8 个实验室测试覆盖新接口，未计入 R5 红灯。其中开发中另发现 acting 查询异常会挡住最终松开，`python -m pytest -q "$A/tests/test_a2_1_r6_lab.py" -k acting_query --tb=short` 在中间实现 1 失败、退出 1。已隔断且死亡时直接做最终清理，其余观察报错时记录并继续进展。最终 `python -m pytest -q "$A"/tests/test_a2_1_r6*.py --tb=short` 为 **41 通过、退出 0**。

旧断言零删除、零放宽。R5 旧手工构造的 Rig 补空 meta。三个旧负对照只在测试实例模拟缺少新起调拦截的旧调用者，继续验证无隔断的危险顺序、设备 late 拒收、离线审计对迟到送达的判罚。正常实现、矩阵和新增越界测试始终启用拦截。另有旧测试刻意构造双停顿等违规，断言检查器仍能检出。

## 5. Linux 开发回归

Debian Linux x86_64，Python 3.12.16、pytest 9.2.0。默认 Python 无 pytest，用现有本地依赖目录，未安装驱动或修改环境包。以下为最终命令，全部退出 0。根目录为 R6 待提交工作树，回放自报的 Git HEAD 仍是当时的 R5。完整回归后只更新交接。

```bash
cd "$ROOT"
export PYTHONPATH=$B/A1_bf9a5d0_review/packages
export TMPDIR=$W/tmp TOP=$W/audited
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTEST_ADDOPTS="-p no:cacheprovider"
fixture=backend/tests/data/tomoe_mortal_blade.csv.gz
sha256sum "$fixture"
python -m pytest -q research/sekiro_agent/tests --tb=short -rs
A2_1_MATRIX_RUNS=100 python -m pytest -q research/sekiro_agent/tests/test_a2_1.py -k matrix --tb=short -rs
A2_1_MATRIX_RUNS=100 A2_1_HOLD_SILENT_SLOTS=3 python -m pytest -q research/sekiro_agent/tests/test_a2_1.py -k matrix --tb=short -rs
python -m research.sekiro_agent.replay --log "$fixture" --lead-ms 100 --check-prefixes
python -m research.sekiro_agent.a2 replay --log "$fixture" --out "$(mktemp -d)/a2"
sed -n '137,147p' research/sekiro_agent/A2_HANDOFF.md | python -
python -B research/sekiro_agent/reviews/r4/recount4.py 2
python -B research/sekiro_agent/reviews/r4/recount4.py 3
python -B research/sekiro_agent/reviews/r4/clock_probe.py
python -B research/sekiro_agent/reviews/wake_probe.py
```

- 全量 **675 通过、17 跳过**。14 个 Windows 进程用例、R3 的身份与启动清理两项、R5 的原生三角色核对一项。两组加长矩阵各 **65 通过、52 未选择**，每格 100 次，未重复计入全量。
- 夹具 SHA-256 `857b6a70f35a03c9041175fdcb13d9c9e35caf4e45d149efaabdf90c9786ee62`。A0 候选、预警、到达、取消 **13/11/11/2**，全部 1,200 前缀一致。A2 候选、决策、取消、模拟按下、发送 **2/15/2/0/0**，`no_reached_3004`，前缀脚本输出 `1200 19`。固定样本不能证明双刀实战效果。
- clock_probe 五次均有两次松开并成功持久化报警，首次松开 0.1445–0.1790 ms。wake_probe 用空管道做 2,000 次 2 ms 等待，超出请求时间的 p50 / p99 / p99.9 / 最大值为 **0.189 / 4.587 / 13.494 / 56.964 ms**。此前中间版探针最大 31.389 ms。两次尾部都超过提前量，最终最大值也超过 2F 和 3S+F。探针没有持键，不能由此判定一次释放超期，同样不能由虚拟矩阵推断有硬实时余量。保留风险给负责人，不调参。

|复算指标|2 槽主线|3 槽对照|
|---|---:|---:|
|运行 / 虚拟命中 / 协议通过|6,500 / 6,500 / 6,500|6,500 / 6,500 / 6,500|
|送达 / 回执回中 / 仅报警|4,807 / 3,607 / 1,200|4,807 / 3,607 / 1,200|
|按下后可核实报警（含仅报警）|1,500|1,500|
|D / 2F / 3S+F 超期|0 / 0 / 0|0 / 0 / 0|
|可核实回中最紧本地余量|6.333 ms|6.333 ms|
|撤销 / 原点停止 / 隔断 / 设备 late|35 / 19 / 81 / 19|35 / 19 / 69 / 31|
|静默判杀 / 本地接管 / 守护者丢失|838 / 324 / 400|790 / 342 / 400|

仅报警的 1,200 次为失焦故障，600 次系统仍按住、另 600 次仅目标仍按住。按原规则验证其报警和锁停，**不计安全松开**。回中超期统计只覆盖有设备回执的样本。

两组分别按 `landed` 严格核了每个终止格。下表为每格 2 槽 / 3 槽有效命中次数，两组分母均为 100。每组持有期间的 900 份分别核了临时及最终松开的不同尝试号、角色、时间区间和设备独立回执，共 1,800 次，监督者 1,200、守护者 600。待按未发生按下，不混入释放计数。

|终止对象|pending|pressed|mid_hold|release_edge|
|---|---:|---:|---:|---:|
|executor|100 / 100|100 / 100|100 / 100|100 / 100|
|supervisor|100 / 100|100 / 100|100 / 100|100 / 100|
|guardian|100 / 100|100 / 100|100 / 100|100 / 100|

### 5.1 与 R5 原版逐次比对

同一 `recount4.py` 在未改实现的 R5 副本以独立 TOP 各跑 2、3，均退出 0。两边按脚本原顺序，以场景、时点、种子为键核对每组 6,500 行。另在仓库外重建各自的 World，核对完整运行内容和设备操作序列，区分操作顺序与复算指标。以下时间均相对虚拟起点。

1. **第一处原始事件变化**两组都是 `agent_stop/pending/0`。54.75 ms 撤销，55 ms 设备拒收，未按下，56 ms 执行器退出。56.25 ms 清理时 R5 由日志中的 down 推断可能持有，先临时、后最终松开。R6 的隔断快照已证实没有持有，省去临时松开，退出复核仍做最终松开。命中和安全结果一致。其他持有中分支可看到先松开再调用终止的顺序变化。
2. **第一处复算指标变化**为 `stall/after_final_check`。两槽种子 23 和三槽种子 6 的期限均为 59.9333 ms，恢复时刻分别为 62.7500 和 77.0000 ms。R5 迟到起调再被设备拒收，R6 起调前判 expired。两槽共 15 行、三槽共 30 行有变化，字段均为 late 和 late_call。逐一回放确认 45 项均无 down，均只记一次 expired。设备 late 从 34/61 降至 19/31，其余为按时起调但到达过晚。送达、回中、仅报警、落点、期限和判杀统计逐次一致。
3. 外部辅助复算以各自检出根置于 PYTHONPATH 首位。命令为 `python -B "$W/compare.py" audited`、`python -B "$W/check_delta.py" R5 audited` 和 `R6 audited`，以及 `python -B "$W/trace_compare.py" <r5tr|r6tr|aud|compare> <2|3>`、`python -B "$W/check_one.py" agent_stop pending 0 <2|3>`。均退出 0。两次 R6 虚拟序列逐组 cmp 一致。脚本和输出不入仓。与矩阵共用 World，仅属开发交叉核对。

### 5.2 提交与可追溯性

这是项目子集，普通 `git write-tree` 在未展开的历史 .dockerignore 对象处返回 128。未改 R5 隔离副本用 `git write-tree --missing-ok` 可精确还原 R5 根树，退出 0。R6 用相同写树方式，逐路径比对两棵树的模式、类型和对象号，确认范围外完全相同；所有新增或改动的 blob 需在本地存在并与工作树字节相同。用 `git commit-tree` 指定唯一父 R5，再以旧值 R5 为条件只更新本地分支。提交号、根树、子树和统计列在交付回报，避免把自身哈希写进被哈希的文件。

```bash
git log -1 --format='%H %P %T'
git rev-parse HEAD:research/sekiro_agent
git diff --shortstat HEAD^ HEAD
git show HEAD:research/sekiro_agent/reviews/A2_1_R5_Claude.md | sha256sum
git status --porcelain
```

## 6. Claude Code 原生 Windows 独立复验

本轮只有本地提交。由负责人安排把**同一个提交**交给 Claude Code。未获授权不得推送或改远程。先核对负责人给出的提交、唯一父 R5、根树与 Agent 树，工作区须干净。Windows 换行转换时以 Git blob 原字节为准。使用原生 Windows venv、独立仓库外 TEMP/TMP/TMPDIR，保留各次退出码和独立证据目录。以下为待执行步骤。

### 6.1 先做定向复核

```powershell
git status --porcelain
git log -1 --format="%H %P %T"
git rev-parse HEAD:research/sekiro_agent
python -B -c "import hashlib,subprocess as s; print(hashlib.sha256(s.check_output(['git','show','HEAD:research/sekiro_agent/reviews/A2_1_R5_Claude.md'])).hexdigest())"
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTEST_ADDOPTS = '-p no:cacheprovider'
$probe = Join-Path $env:TEMP ('A21-R6-target-' + [guid]::NewGuid())
python -B -m pytest -q research/sekiro_agent/tests/test_a2_1_r6.py research/sekiro_agent/tests/test_a2_1_r6_lab.py research/sekiro_agent/tests/test_a2_1_process.py --tb=short -rs
$LASTEXITCODE
python -B -m research.sekiro_agent.a2_1 soak --out $probe --runs 3 --hold-silent-slots 2 --only normal kill_supervisor kill_executor kill_guardian executor_hang@before_up executor_crash@after_down
$LASTEXITCODE
```

- 这是现有格的短诊断，不代替完整回归。独立检验监督者死亡靠近计划松开的情形，尤其 20/200 ms 冷读、抛错和死亡迟迟不确认。对照设备首次受理、角色独立确认与最终确认，量出相对终止调用的耗时、相对计划、D 和从原始触发算起的 2F 余量。检查守护者 timer、监督者本地接管、静默 3S+F 及单故障叠加满载。
- 核发出间隔、尾部漏槽、批准请求、未发、超时和是否背靠背。独立将时钟推过起调期限，检查 expired、无调用及真实晚到仍拒收。核三种待按角色的 accept、accepted、终止调用、断连、清理和死亡顺序。身份核对仍含真实解释器、Job、ACTIVE、PID 和创建时间。
- 终止待按要求接受后独立生效早于计划按下，未提前放弃也没有按下。其他三格仍分别为送达后 (0,4] ms、送达后 5 ms 起至计划松开前 10 ms（不含）、计划松开前 10 ms（含）至前 4 ms（不含）。严格要求对应清理者在计划松开前首次回中；即便未命中，也要独立审查三个安全上限。

### 6.2 在最终受审版本跑完整脚本

```powershell
python -B research/sekiro_agent/reviews/windows_r6.py
$LASTEXITCODE
# $first 为上面打印的首跑证据根，另开目录写重检汇总
python -B research/sekiro_agent/reviews/windows_r6.py --check-only $first
$LASTEXITCODE
```

1. 保留 R5 原脚本。R6 复用其未改的命令、目录集合、负载与句柄清理、逐目录 CLI 检查，再独立补核 v6。不要直接用 R5 入口审 v6。Windows 全量测试、sim、空闲两槽 60×20、三槽 12×20、满载两组各 5×100。每个逻辑处理器一个本次启动的普通优先级负载进程。只通过自有句柄清理，核两段 CPU 实测、提前退出、退出码和 workers_left。负载不足单列缺证。
2. 五格仍为 normal 和执行器 hang/crash 在 after_down、before_up 的四种组合。卸载负载后应有 **1 + 1,200 + 240 + 500 + 500 = 2,441** 份独立检查。核版本、空缺和额外路径、槽数、身份、退出码、判定、违规、缺证、放弃、逐次释放和报警。无样本不能推断余量。
3. checks.jsonl 留每次决定、请求、时间、设备和回执，summary.json 分组分格。重点查看 supervisor_loss、local_margin、stop_margin、accept_to_request、heartbeat、approval_not_sent、各终止格 verified_hits 与 reason_*、zero_hit_termination_cells、executor_at_kill 和 unwitnessed_edges。后者指设备边沿未配到角色确认，须回原日志审查，不能借用下一条确认。正常格把 exit、设备断连与 kill 或计时隔断分别对时，不从无 exit 直接推断进程存活。
4. 任一未命中或缺证均保留，脚本可非零。保留 version.json、commands.json、load.json、各阶段日志、checks.jsonl、summary.json 及原始运行目录。重检将版本对照写入新目录的 source.json，逐目录结果应一致。不要覆盖首跑、只拣通过项或把 Linux 结果填入 Windows 表。

## 7. 收尾条件、风险和负责人决定

- **阻塞项**包括已证晚按、错按、多按、任何硬上限超期、失控或撤权后恢复均判不通过。关键证据缺失判不完整，包括单故障叠加满载未充分验证、任一终止格无有效命中、身份或释放证据不足、需要报警但未证实持久化。Windows 结果未取得前不建议验收。仅在无已证安全违规且关键证据齐备后建议负责人收尾。
- **可后移项**包括能够逐次证明安全的保守误停、亚毫秒优化、扩展诊断、报警和恢复状态扩展、参数寻优、大规模稳定性统计、特殊姿态及其他战斗分支。保留原始不完整判定。仅实质违规或关键缺证才追加针对性工作，不自动发起全面 R7。
- **保障边界**涉及共用设备服务或管道阻塞、两名清理者同时死亡或停顿、系统冻结、前台和目标实例切换、模拟共用键归属、存储失败均无硬实时承诺。模拟原点闸门和独立回执不能直接外推到实机。双停顿风险不得用来豁免单故障加满载。
- **待负责人决定的事项**包括计划不变时新心跳是否仍使旧批准失效、两项提前量是否保留、两槽挂死判定及相关误停成本是否接受。本轮没有调整。负责人决定验收及是否推送。

## 8. 仅记录后续目标

另获负责人授权后，最短路径为**隔离窗口验证 → 游戏安全区短按和两次按键间隔校准 → 巴流弦一郎同一次 3004 双完美弹反实测**。无需先打一场只测第一刀的实战。大规模稳定性验证可以后置。

一次攻击播放内两刀都由 Agent 独立负责。按同一播放标识逐击记录 Agent 与玩家来源、按下和松开、实际判定，并分别证明两刀均为 Agent 完美弹反，才算整套成功。每刀至多一次独立短按，不长按兜底、不抖刀、不补发、不跨套拼接。任一刀普通格挡、受击或漏弹判整套失败；玩家代弹或介入不算 Agent 独立成功；证据不足单列。逐击重新检查许可和有效前提，失效或未知立即停，保留人工接管和急停，绝不为凑两次按下强发第二刀。本轮未实施任何真实发键，未进入 A2.2。
