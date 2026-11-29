# 读取游戏状态（可行性测试，2026-11-29）

**问题**：录像认招有客观上限（Boss 不在画面里、被狼挡住、被打断的招式只差最后几帧）。能不能在你打 Boss 时直接从游戏里读出每一帧的状态：Boss 当前的动画 ID、血量、架势，狼的血量、架势？

**判定**：在一段开发者菜单战斗里，读出的 Boss 动画 ID 和叠加层逐帧对比，几乎 100% 一致就算可行。可行以后，产品形态（独立 app 还是 mod）由你决定。

## 原则

- **只读**。`sekiro_state.py` 用 `PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION` 打开 `sekiro.exe`，只调用 `ReadProcessMemory`。不写游戏内存，不注入，不改游戏文件。
- 只用 Python 标准库，不在研究环境里装任何东西（解码要保持完全一致）。
- 读出的日志放在 `research/game_state/work/`，不提交。

## 内存结构的来源

血量、架势、位置、敌人列表、锁定点的偏移量来自 GrigLog 的 [SekiroNumbersMod](https://github.com/GrigLog/SekiroNumbersMod)（`NumbersModDll/data.h`）。这个仓库没有许可证文件，所以这里只用了偏移量这个事实，没有复制它的代码。

动画 ID 不在它的列表里。`discover` 自己找：锁定弦一郎以后，每秒约 30 次读他的各个模块结构，找出那些"每次读到的值都是弦一郎 TAE 里的动画 ID"、并且经常变化的 int32 字段。动画 ID 列表来自 `research/ground_truth/engine/c7100_tae_ids.txt`、`c7110_tae_ids.txt`，例如 `a000_003076` 就是 3076。

## 步骤

1. **`probe`**：游戏开着、进入存档以后运行。打印狼的血量和架势、附近的敌人、锁定目标。和画面上的数字对一下。
2. **`discover <秒数>`**：先运行，它会等你锁定弦一郎（最多 15 分钟），然后采样指定的秒数。这段时间正常打就行，Boss 要多出几招。输出动画 ID 所在的模块编号和偏移。
3. **`log <out.csv> --anim <编号>:<偏移>`**：每秒 60 次记录，游戏关闭时自动停止。你同时用 OBS 录开发者菜单战斗。
4. **对比**（脚本待写）：用狼的扣血时刻把日志和录像对齐，再把日志里的 Boss 动画 ID 和叠加层读出的动画逐帧比较。

游戏版本：1.06（`sekiro.exe` 的 SHA-256 记在 `research/ground_truth/rulesets/vanilla.json`）。
