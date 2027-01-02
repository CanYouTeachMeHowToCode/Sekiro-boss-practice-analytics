# 自有隔离窗口 · 单次 K

此目录只处理固定的两个 Win32 窗口。没有游戏目标、设备读取、钩子、直接投递键盘消息或自动重试。正常版不含故障注入，崩溃测试是单独编译的程序。与 A2.1 和内存桩分开构建，不改变其代码或参数。

- [构建器](build.py) 使用已安装的 .NET SDK 和本机引用程序集。`inspect` 没有切换或发键入口，`window_keyboard` 多编入 [Keyboard.cs](Keyboard.cs)，`window_crash` 再加上唯一的故障：按键进程在按住 K 约 20 ms 时直接退出。构建本身不生成票据，不启动程序。
- [启动器](start.py) 由负责人本人在解锁的电脑前运行。它核对程序摘要、游戏是否关闭、锁停和输入法，签一张 15 分钟、只对这个程序有效的票据，启动一次并用一句话说明结果。它不重试。只有零按键、无报警、进程已退出的上一次会话，才能由负责人按回车关闭，其他情况一律拒绝（[测试](../tests/test_own_window_start.py)）。
- [控制进程](Controller.cs) 核对阶段、单次授权、摘要、机器、期限及锁停。绑定本轮实例后先持久化一次性屏障。独立恢复进程持有原桌面句柄。控制窗口与收件窗口位于新桌面，在用户点击前不接受按下。桌面激活后 Windows 会放上自己的窗口，这些窗口只记录程序名和窗口类，不作为拦截条件；K 的去向由键盘焦点决定，每次调用前核对。操作员应先确认游戏关闭、没有按住任何键。下方 C 可停止。停止文件为本机状态目录中的 `STOP`。
- [窗口过程](Windows.cs) 由 T 收取本次标记和对应 K 的状态转换，C 只作停止与对照。两个窗口都关闭输入法，否则中文或日文输入法会先取走 K。执行器、监督者与守护者为三个其他进程。独立 T 对自己的按松、两次系统调用返回及最终中立作见证。除本次 K 外不记录键值。停止只撤销新按下，已有配对只在去向可信时清理。手动确认不代替时限内的最新心跳与批准。
- [原始字段](Session.cs) 使用本机单调计时器 tick。调度空档、角色退出和输入桌面丢失仍有风险。不能保证系统停顿时自动返回或按时松开。单机同权限参与方是可信前提，标记和本机摘要不抵抗恶意篡改。程序不阻断人的键盘或鼠标，不读实体键态，无法自动证明修饰键未被按住。
- [独立复算](recount.py) 只读取会话、构建、绑定和封存文件，不加载设备、窗口或项目代码。命令形式为 `python.exe -I -B -X utf8 recount.py 会话目录 对应构建目录`。必须同时检查分类与问题清单。正常短按归类为 `W00`，按住期间崩溃并由其他进程在 2F 内松开归类为 `S04-H`，没有按键的记录为 `NO_PRESS`。不清除旧屏障或锁停。
- 每次运行都要负责人单独授权并在场点击确认。票据绑定这一次的程序摘要、机器和会话，最长 15 分钟，只能按一次，用过即封存。
- 实测结果和没有覆盖的范围见[进度记录](../A2_PROGRESS.md#自有测试窗口2026-12-30)。单次成功不能外推到故障场景、游戏收件或同一次 3004 的两刀完美弹开。

## Windows 接口边界

[系统插入接口](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)没有窗口句柄参数，键盘路由依赖[当前焦点](https://learn.microsoft.com/en-us/windows/win32/inputdev/about-keyboard-input)。因此使用临时[输入桌面](https://learn.microsoft.com/en-us/windows/win32/winstation/desktops)，再次核验进程、线程、窗口、当前桌面和实际焦点。最终检查与系统调用仍有间隙，C 的零边沿不证明系统其他部分绝不可能受影响。

[SwitchDesktop](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-switchdesktop) 只在部分失败时设置最后错误。分开保存调用结果与[活动状态](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getuserobjectinformationw)，用 [OpenInputDesktop](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-openinputdesktop) 再查名称。首次记录只有联合判断，不能倒推出唯一原因。
