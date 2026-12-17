# M8：狼的应对怎么认

由 `research/game_state/m8_wolf_responses.py` 从分析代码（`analysis/sekiro_analysis/gamelog/responses.py`）和第 1 步的狼动画分类表生成。"日志里开始次数"是本机 15 份辅助程序日志里这个动画开始的次数（一次动作常常是几个动画接着播，比如出刀和收刀）。这 15 份里有 6 份是同一场天守阁战斗（2026-12-13 发现），所以天守阁常见的动画偏多；分类不受影响。

## 顺序

每一下按下面的顺序定一个应对：

1. **游戏的判定**：这一下碰到狼时（近身攻击在判定开始前 0.1 秒到结束后 0.1 秒内；射击按顺序对到每一发），狼开始了弹开、格挡、识破或接雷的动画，应对就是它。
   - 补按：上一次按防御的窗口已过、又在挨打那一帧补按，游戏按格挡结算、动画却是弹开 → 记**格挡**（注明补按）。
   - 补按看狼扣的架势（你定的，2026-12-16）：是这一招 AtkStam 折算后的 1.7–2.3 倍记格挡，0.8–1.2 倍仍是弹开；一点 AtkStam 扣多少架势，每份日志用普通弹开的中位数校准（至少 5 次）。架势判断不了（狼的架势已经空了，或者日志里普通弹开太少）才看扣血：交了护身符的存档补按会掉格挡的血；没交护身符时格挡不掉血，就认不出来（记弹开）。
   - 死亡盖住判定：这一下把狼打死、防御窗口还开着、这一招带完美弹开挡不住的非物理伤害、不是危字攻击 → 记**弹开**（注明死亡盖住了判定）。
   - 举着刀被打崩（`DeflectGuardBreak`）→ 记**格挡**，结果加"被打崩"。
   - 招式雷反（樱舞）：狼最后的动作是战技，雷碰到他但没掉血，随后 Boss 被反回去的雷击中（狼用任何方式把雷扔回去后 3 秒内，Boss 一帧掉了满血的 10% 以上）→ 记**雷反**（注明招式）。只有受击叠加层不算。
2. **狼在做什么**：没有判定时，看这一下到来之前（到碰到为止；没碰到时到判定结束，射击到大约飞到的时刻）狼**最后开始**的那个动作：垫步（判定开始前 0.4 秒内）、跳（1.2 秒内起跳且判定开始前没落地）、义手忍具（1.0 秒内）、战技（1.0 秒内）、进攻（1.0 秒内）、举刀没挡到（1.0 秒内按防御且判定开始前没松手）。只看最后一个动作：它过期了、或者是移动、落地、松开防御、识破反击这类动作，就没有应对，不会退回去用更早的动作；弹开、格挡和待机不打断举着的刀。判定开始之后才开始的动作也算（判定期间垫步、按防御），挨打那一帧才开始的不算（来不及了）；被前一下打中之后，之前的动作不再算数。
3. 都没有：**没观察到应对**。判定自相矛盾（同一下有两种判定）：**看不出来**。
4. 分类表里没有的狼动画（新版本或没见过的动作）出现在这一下附近时，这一下注明"未知动画"，测量时单独统计。

每一下另记按键证据：最后一次按防御是哪一种（第几次连按）、离挨打多久、完美弹开窗口还开着没有。弹开、格挡动画里有一段 0.3 秒（力度小和中的从 0 秒起，大的从 0.4 秒起，特大的从 1.0 秒起；弹开飞行物和拼刀演出没有），这时再按播的是叠加层 `AddHardDeflectGuard`（299060），它自己带 0.3 秒窗口；这一段结束时，游戏凭这次按键自动举刀（多为 50203002），不是又按了一次，所以按键时刻算叠加层开始的时刻。它只作按键证据，不算"举刀没挡到"这个应对（你定，2026-12-13）。

## 弹开（游戏判定）

完美弹开。Repartition（拼刀演出）也是弹开，结果多记"双方震开"；`StandDeflectHardMinimum` 是弹开飞行物；`HardDeflectDmgLarge` 是补按时的带伤害弹开（按补按规则记格挡）。

完美弹开正好打空 Boss 的架势时，播的不是上面这些：`HardDeflectStagger`，或者直接接忍杀的 `…510100`（它仍是忍杀动画）。`…510100` 只在三个条件都满足时，算它对上的那一下的弹开：完美弹开窗口开着、正好对上一下已经到达的近身攻击、那一下还没有别的判定也没打中你。两种都注明“打空架势”（`broke`）（你定，2026-12-13）。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 50130102 | StandDeflectHardSmall_R | 745 |  |
| 50130101 | StandDeflectHardSmall_L | 640 |  |
| 50130301 | StandDeflectHardLarge_L | 158 |  |
| 50130201 | StandDeflectHardMiddle_L | 109 |  |
| 50130202 | StandDeflectHardMiddle_R | 95 |  |
| 50139910 | StandDeflectHardRepartitionRival | 83 | Repartition，双方震开 |
| 50130000 | StandDeflectHardMinimum | 69 | 弹开飞行物 |
| 50130302 | StandDeflectHardLarge_R | 18 |  |
| 50130700 | StandDeflectHardExLarge | 16 |  |
| 50139930 | StandDeflectHardRepartitionOsa | 3 | Repartition，双方震开 |
| 50139900 | StandDeflectHardRepartition | 3 | Repartition，双方震开 |
| 50130200 | StandDeflectHardMiddle_F | 2 |  |
| 50130300 | HardDeflectDmgLarge | 2 | 补按时出现，记格挡 |
| 50130100 | StandDeflectHardSmall_F | 2 |  |
| 50190501 | HardDeflectStagger_L | 1 | 打空 Boss 架势 |

## 格挡（游戏判定）

没弹准：交了护身符会掉血（一心的 3003 例外，格挡本来就不掉血）。举着刀被打崩也算格挡。不管防御是刚按的、按住多久（长按），还是连按后窗口过了，游戏都一样结算：狼的架势扣弹开的 2 倍，Boss 播被格挡的反应（2026-12-16 按你说的核对，两份存档和测试者A的日志里 212 下近身格挡，没有一次播被弹开的反应）。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 50120101 | StandDeflectEasySmall_V1_L | 10 |  |
| 50120105 | StandDeflectEasySmall_V2_R | 9 |  |
| 50120000 | StandDeflectEasyMinimum | 8 |  |
| 50120201 | StandDeflectEasyMiddle_V1_L | 7 |  |
| 50120102 | StandDeflectEasySmall_V1_R | 6 |  |
| 50190100 | DeflectGuardBreak | 6 | 防御被打崩，结果加被打崩 |
| 50120104 | StandDeflectEasySmall_V2_L | 5 |  |
| 50120202 | StandDeflectEasyMiddle_V1_R | 4 |  |
| 50120205 | StandDeflectEasyMiddle_V2_R | 3 |  |
| 50120301 | StandDeflectEasyLarge_L | 2 |  |
| 50120302 | StandDeflectEasyLarge_R | 1 |  |
| 50129930 | StandDeflectEasyRepartitionOsa | 1 | Repartition 的格挡版，双方震开 |
| 50129910 | StandDeflectEasyRepartitionRival | 1 | Repartition 的格挡版，双方震开 |
| 50120100 | StandDeflectEasySmall_V1_F | 0 |  |
| 50120103 | StandDeflectEasySmall_V2_F | 0 |  |
| 50120200 | StandDeflectEasyMiddle_V1_F | 0 |  |
| 50120203 | StandDeflectEasyMiddle_V2_F | 0 |  |
| 50120204 | StandDeflectEasyMiddle_V2_L | 0 |  |
| 50120700 | StandDeflectEasyExLarge | 0 |  |
| 50190150 | （日志里没出现过） | 0 | 防御被打崩，结果加被打崩 |

## 识破（游戏判定）

原地垫步碰上危字突刺后的识破反击，前缀随 Boss 不同；`…511100` 是识破后直接忍杀。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 227511800 | a000_511800 | 63 |  |
| 228511800 | a000_511800 | 55 |  |
| 221511800 | a000_511800 | 27 |  |
| 243511800 | a000_511800 | 27 |  |
| 242511800 | a000_511800 | 23 |  |
| 228511100 | a000_511100 | 1 |  |
| 227511100 | a000_511100 | 1 |  |
| 242511100 | a000_511100 | 0 |  |

## 雷反（游戏判定）

在空中接住雷就算雷反，不管有没有反回去；反回去时会接着播"送回"的动画，没反回去落地会被电（那是受击）。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 102930 | AirDamageElectroChargeWeakStart | 20 | 接住雷 |
| 102900 | （日志里没出现过） | 0 | 接住雷 |

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 50308910 | AirWeakElectroReceiveAttack | 19 | 送回去（雷反成功的证据，不单独算应对） |
| 50308900 | （日志里没出现过） | 0 | 送回去（雷反成功的证据，不单独算应对） |

## 垫步

判定开始前 0.4 秒内开始的垫步。原地垫步碰上危字突刺会变成识破（看上面）。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 213301 | GroundStep_F | 321 |  |
| 213300 | GroundStep_N | 207 |  |
| 213304 | GroundStep_R | 126 |  |
| 213302 | GroundStep_B | 98 |  |
| 206120 | StandStepFromDown_FaceDown_N | 31 |  |
| 206100 | StandStepFromDamage_F | 26 |  |
| 213303 | GroundStep_L | 24 |  |
| 206121 | StandStepFromDown_FaceDown_B | 11 |  |
| 206110 | StandStepFromDown_FaceUp_N | 10 |  |
| 206123 | StandStepFromDown_FaceDown_R | 10 |  |
| 206122 | StandStepFromDown_FaceDown_L | 9 |  |
| 206111 | StandStepFromDown_FaceUp_B | 6 |  |
| 206113 | StandStepFromDown_FaceUp_R | 4 |  |
| 206112 | StandStepFromDown_FaceUp_L | 3 |  |
| 206101 | StandStepFromDamage_B | 2 |  |

## 跳

判定开始前 1.2 秒内起跳、判定开始前还没落地。空中踢、踩头也算跳。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 201001 | VerticalGroundJumpReady | 238 | 起跳 |
| 201011 | VerticalGroundJumpStart | 234 | 起跳 |
| 213100 | AirKick | 156 | 空中踢 / 踩头 |
| 213115 | AirKickEnemyJumpStart_F_Lock | 134 | 空中踢 / 踩头 |
| 201100 | LockonForwardGroundJumpReady | 14 | 起跳 |
| 201110 | LockonForwardGroundJumpStart | 13 | 起跳 |
| 201105 | GroundJumpReady_F_R | 5 | 起跳 |
| 201115 | GroundJumpStart_F_R | 5 | 起跳 |
| 201104 | GroundJumpReady_F_L | 4 | 起跳 |
| 201114 | GroundJumpStart_F_L | 4 | 起跳 |
| 201103 | RightsideGroundJumpReady | 3 | 起跳 |
| 201113 | RightsideGroundJumpStart | 3 | 起跳 |
| 201102 | LedftsideGroundJumpReady | 3 | 起跳 |
| 201112 | LeftsideGroundJumpStart | 3 | 起跳 |
| 201107 | GroundJumpReady_B_R | 2 | 起跳 |
| 201117 | GroundJumpStart_B_R | 2 | 起跳 |
| 213113 | AirKickEnemyJumpStart_R | 2 | 空中踢 / 踩头 |
| 201301 | CoverToWallJumpReady | 1 | 起跳 |
| 201384 | WallPositioningJumpStart_F_L | 1 | 起跳 |
| 201000 | ForwardGroundJumpReady | 1 | 起跳 |
| 201010 | ForwardGroundJumpStart | 1 | 起跳 |
| 201106 | GroundJumpReady_B_L | 0 | 起跳 |
| 201116 | GroundJumpStart_B_L | 0 | 起跳 |

落地的动画不算起跳，只用来判断"已经落地了"：

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 201050 | GroundJumpLandReady_V | 58 | 落地 |
| 201040 | LandVerticalGroundJump | 17 | 落地 |
| 201143 | LandGroundPositioningJump_R | 4 | 落地 |
| 201144 | LandGroundPositioningJump_F_L | 3 | 落地 |
| 201140 | LandGroundPositioningJump_F | 2 | 落地 |
| 201147 | LandGroundPositioningJump_B_R | 1 | 落地 |
| 201145 | LandGroundPositioningJump_F_R | 1 | 落地 |
| 201142 | LandGroundPositioningJump_L | 1 | 落地 |
| 201055 | GroundJumpLandReady_F | 0 | 落地 |
| 201146 | LandGroundPositioningJump_B_L | 0 | 落地 |

## 义手忍具

判定开始前 1.0 秒内用的义手忍具。按动画编号段分是哪一种：704 段是手里剑（你确认），其他 9 段等以后用到再定名。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 70410000 | GroundSubAttackDeriveAttackCombo1 | 16 | 704 段：手里剑 |
| 70400000 | GroundSubAttackCombo1 | 14 | 704 段：手里剑 |
| 70400100 | GroundSubAttackCombo1Release | 14 | 704 段：手里剑 |
| 70400010 | GroundSubAttackCombo2 | 6 | 704 段：手里剑 |
| 70400110 | GroundSubAttackCombo2Release | 6 | 704 段：手里剑 |
| 70400020 | GroundSubAttackCombo3 | 1 | 704 段：手里剑 |
| 70400120 | GroundSubAttackCombo3Release | 1 | 704 段：手里剑 |
| 70401000 | SprintSubAttack | 1 | 704 段：手里剑 |
| 70401100 | SprintToSubAttackRelease | 1 | 704 段：手里剑 |
| 71400000 | GroundSubAttackCombo1 | 0 |  |
| 71400100 | GroundSubAttackCombo1Release | 0 |  |
| 71410000 | GroundSubAttackDeriveAttackCombo1 | 0 |  |

## 战技

判定开始前 1.0 秒内用的战技（你定的，2026-12-16：单独一类，状态名含 SpecialAttack）。按动画编号段记是哪一种，比如 1103 是樱舞；樱舞把雷打回去照旧记雷反（注明招式）。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 110316700 | GroundSpecialAttackJumpReady | 20 | 1103 段 |
| 110316710 | GroundSpecialAttackJumpStart | 20 | 1103 段 |
| 110316730 | GroundSpecialAttackJumpFallLoop | 20 | 1103 段 |
| 110316740 | LandGroundSpecialAttackJumpFallLoop | 2 | 1103 段 |
| 102316000 | GroundSpecialAttackCombo1 | 0 | 1023 段 |
| 102316010 | GroundSpecialAttackCombo2 | 0 | 1023 段 |
| 102316100 | GroundSpecialAttackCombo1Release | 0 | 1023 段 |
| 102316200 | AirSpecialAttack | 0 | 1023 段 |
| 106316000 | GroundSpecialAttackCombo1 | 0 | 1063 段 |
| 106316010 | GroundSpecialAttackCombo2 | 0 | 1063 段 |
| 106316110 | GroundSpecialAttackCombo2Release | 0 | 1063 段 |
| 106316200 | AirSpecialAttack | 0 | 1063 段 |

## 进攻

判定开始前 1.0 秒内你在出刀，或者你的刀刚被它弹开（你定的，12-09 测试录像 5:03.1）。

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 50300000 | GroundAttackCombo1 | 635 | 你的攻击 |
| 50300100 | GroundAttackCombo1Release | 568 | 你的攻击 |
| 50300010 | GroundAttackCombo2 | 507 | 你的攻击 |
| 50300110 | GroundAttackCombo2Release | 503 | 你的攻击 |
| 50300001 | GroundAttackCombo1Reverse | 324 | 你的攻击 |
| 50300101 | GroundAttackCombo1ReverseRelease | 320 | 你的攻击 |
| 50308000 | AirComboAttack1 | 156 | 你的攻击 |
| 50313001 | GroundStepAttack_F | 149 | 你的攻击 |
| 50308010 | AirComboAttack2 | 138 | 你的攻击 |
| 50300020 | GroundAttackCombo3 | 106 | 你的攻击 |
| 50313101 | GroundStepAttackRelease_F | 95 | 你的攻击 |
| 50313004 | GroundStepAttack_R | 57 | 你的攻击 |
| 50302010 | SprintAttack_L | 38 | 你的攻击 |
| 50302110 | SprintAttackRelease_L | 33 | 你的攻击 |
| 50300011 | GroundAttackCombo2Reverse | 32 | 你的攻击 |
| 50300111 | GroundAttackCombo2ReverseRelease | 32 | 你的攻击 |
| 50313104 | GroundStepAttackRelease_R | 31 | 你的攻击 |
| 50302011 | SprintAttack_R | 27 | 你的攻击 |
| 50302111 | SprintAttackRelease_R | 26 | 你的攻击 |
| 50300030 | GroundAttackCombo4 | 15 | 你的攻击 |
| 50313000 | GroundStepAttack_N | 8 | 你的攻击 |
| 50300040 | GroundAttackCombo5 | 6 | 你的攻击 |
| 50313100 | GroundStepAttackRelease_N | 5 | 你的攻击 |
| 50313003 | GroundStepAttack_L | 1 | 你的攻击 |
| 50313103 | GroundStepAttackRelease_L | 1 | 你的攻击 |
| 50308020 | AirComboAttack3 | 0 | 你的攻击 |
| 50313002 | GroundStepAttack_B | 0 | 你的攻击 |

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 50140000 | EasyDeflectedR | 507 | 你的刀被弹开 / 挡住 |
| 50305000 | EasyDeflectedAtkR | 474 | 你的刀被弹开 / 挡住 |
| 50305100 | EasyDeflectedAtkRelease_R | 474 | 你的刀被弹开 / 挡住 |
| 50150000 | HardDeflectedR | 474 | 你的刀被弹开 / 挡住 |
| 50140001 | EasyDeflectedL | 442 | 你的刀被弹开 / 挡住 |
| 50305001 | EasyDeflectedAtkL | 347 | 你的刀被弹开 / 挡住 |
| 50305101 | EasyDeflectedAtkRelease_L | 347 | 你的刀被弹开 / 挡住 |
| 50304012 | HardDeflectAtkSmallR | 269 | 你的刀被弹开 / 挡住 |
| 50150001 | HardDeflectedL | 263 | 你的刀被弹开 / 挡住 |
| 50304112 | HardDeflectAtkReleaseSmall_R | 147 | 你的刀被弹开 / 挡住 |
| 50304011 | HardDeflectAtkSmallL | 121 | 你的刀被弹开 / 挡住 |
| 50304111 | HardDeflectAtkReleaseSmall_L | 91 | 你的刀被弹开 / 挡住 |
| 50142000 | AirDeflectedAdd | 79 | 你的刀被弹开 / 挡住 |
| 50304010 | HardDeflectAtkSmallF | 0 | 你的刀被弹开 / 挡住 |
| 50304020 | HardDeflectAtkMiddleF | 0 | 你的刀被弹开 / 挡住 |
| 50304021 | HardDeflectAtkMiddleL | 0 | 你的刀被弹开 / 挡住 |
| 50304022 | HardDeflectAtkMiddleR | 0 | 你的刀被弹开 / 挡住 |
| 50304110 | HardDeflectAtkReleaseSmall_F | 0 | 你的刀被弹开 / 挡住 |
| 50304120 | HardDeflectAtkReleaseMiddle_F | 0 | 你的刀被弹开 / 挡住 |
| 50304121 | HardDeflectAtkReleaseMiddle_L | 0 | 你的刀被弹开 / 挡住 |
| 50304122 | HardDeflectAtkReleaseMiddle_R | 0 | 你的刀被弹开 / 挡住 |

## 举刀没挡到

判定开始前 1.0 秒内按了防御、判定开始前没松手，游戏却没给弹开、格挡、识破的判定（你定的，12-09 测试录像 5:58.0）。多数是没够到你；碰到了却没判定的很少（危字攻击挡不住、挨打那一帧补按、可能从侧面或背后来）。

按防御（每按一次开始一个举起防御的动画，连按时窗口变短，这是连按惩罚；窗口来自狼的动画事件表 TAE 里的 SpEffect 105010）：

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 50203000 | StandToDeflectGuard | 1432 | 完美弹开窗口 0–0.2 秒 |
| 50203002 | StandToDeflectGuard1Reverse | 680 | 完美弹开窗口 0–0.2 秒 |
| 50203005 | StandToDeflectGuard2 | 121 | 完美弹开窗口 0–0.1 秒 |
| 50203006 | StandToDeflectGuard3 | 34 | 完美弹开窗口 0–0.0667 秒 |
| 50206200 | StandHitToDeflectGuard | 13 | 完美弹开窗口 0.5–0.7 秒 |
| 50203007 | StandToDeflectGuard4 | 4 | 没有完美弹开窗口 |
| 50203300 | FreeFallDeflect | 2 | 完美弹开窗口 0–0.2 秒 |
| 50203001 | SprintToDeflectGuard | 1 | 完美弹开窗口 0–0.4 秒 |
| 50206202 | StandDeflectGuardFromDamage_L | 1 | 完美弹开窗口 0.5–0.7 秒 |
| 50203100 | （日志里没出现过） | 0 | 完美弹开窗口 0–0.2 秒 |
| 50203400 | （日志里没出现过） | 0 | 完美弹开窗口 0–0.2 秒 |
| 50206201 | StandDeflectGuardFromDamage_B | 0 | 完美弹开窗口 0.5–0.7 秒 |
| 50206203 | StandDeflectGuardFromDamage_R | 0 | 完美弹开窗口 0.5–0.7 秒 |
| 76405010 | （日志里没出现过） | 0 | 完美弹开窗口 0–0.4 秒 |
| 76405011 | （日志里没出现过） | 0 | 完美弹开窗口 0–0.4 秒 |
| 76405012 | （日志里没出现过） | 0 | 完美弹开窗口 0–0.4 秒 |
| 76405060 | （日志里没出现过） | 0 | 完美弹开窗口 0–0.8 秒 |
| 76421000 | （日志里没出现过） | 0 | 完美弹开窗口 0–0.4 秒 |
| 76421040 | （日志里没出现过） | 0 | 完美弹开窗口 0–0.4 秒 |

松手（之后就不算举着刀）：

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 50203010 | DeflectGuardToStand | 181 | 松开防御 |
| 50203012 | DeflectGuardToStandMoveRun | 1 | 松开防御 |

## 碰到了的证据（定结果用，不是应对）

受击、被打崩、被抓、死亡的动画说明这一下碰到了狼（叠加层也算，比如樱舞时的 `AddDamageStart_F`）；掉血、被打崩、死亡从狼的血和事件来。地上被雷电到（`GroundDamageElectricShock*`）算受击。

**受击**

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 100300 | StandDamageLarge_F | 38 |  |
| 100202 | StandDamageMiddle_F | 37 |  |
| 100102 | StandDamageSmall_F | 32 |  |
| 100002 | AddDamageStart_F | 14 |  |
| 100311 | StandDamageLargeDown_FaceDown | 12 |  |
| 100700 | StandDamageExLargeBlowStart_F | 11 |  |
| 100720 | StandDamageExLargeBlowLand_F | 11 |  |
| 100500 | StandDamageLargePound | 10 |  |
| 100400 | StandDamageLargeBlowStart_F | 9 |  |
| 100420 | StandDamageLargeBlowLand_F | 9 |  |
| 192920 | GroundDamageElectricShockWeak | 4 | 雷电（地上） |
| 102000 | AirDamageMinimumAdd | 3 |  |
| 100301 | StandDamageLarge_B | 3 |  |
| 100201 | StandDamageMiddle_R | 3 |  |
| 100101 | StandDamageSmall_R | 2 |  |
| 100200 | StandDamageMiddle_L | 2 |  |
| 102700 | AirDamageExLargeBlowStart_F | 2 |  |
| 102720 | AirDamageExLargeBlowLand_F | 2 |  |
| 100001 | AddDamageStart_R | 1 |  |
| 50206202 | StandDeflectGuardFromDamage_L | 1 |  |
| 100203 | StandDamageMiddle_B | 1 |  |
| 193020 | GroundDeathStartElectricShockWeak | 1 | 雷电（地上） |
| 100701 | StandDamageExLargeBlowStart_B | 0 |  |
| 100721 | StandDamageExLargeBlowLand_B | 0 |  |
| 50206201 | StandDeflectGuardFromDamage_B | 0 |  |
| 50206203 | StandDeflectGuardFromDamage_R | 0 |  |

**被打崩**

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 190000 | DamageBreakStagger_F | 10 |  |
| 50190100 | DeflectGuardBreak | 6 | 防御被打崩（算格挡） |
| 191000 | StandDamageBreakDamage | 1 |  |
| 190001 | DamageBreakStagger_B | 0 |  |
| 190011 | StandDamageBreakDown_FaceDown | 0 |  |

**被投**

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 221600120 | a000_600120 | 5 |  |
| 221600121 | a000_600120_DeathStart | 5 |  |
| 221610122 | a000_600120_RevivalStayLoop | 3 |  |
| 221610123 | a000_600120_Revival | 3 |  |
| 228600180 | a000_600180 | 2 |  |
| 228600181 | a000_600180_DeathStart | 2 |  |
| 221610121 | a000_600120_DeathLoop | 2 |  |
| 227600170 | a000_600170 | 1 |  |
| 227600171 | a000_600170_DeathStart | 1 |  |
| 227610171 | a000_600170_DeathLoop | 1 |  |
| 228610182 | a000_600180_RevivalStayLoop | 1 |  |
| 228610183 | a000_600180_Revival | 1 |  |
| 221600110 | a000_600110 | 1 |  |
| 221600111 | a000_600110_DeathStart | 1 |  |
| 221610112 | a000_600110_RevivalStayLoop | 1 |  |
| 221610113 | a000_600110_Revival | 1 |  |
| 228610181 | a000_600180_DeathLoop | 1 |  |

**死亡**

| 动画 | 状态名 | 日志里开始次数 | 说明 |
|---|---|---|---|
| 110000 | GroundDeathStart_F | 37 |  |
| 110011 | GroundDeathLoop_B | 11 |  |
| 110700 | StandDamageDeathExLargeBlowStart_F | 6 |  |
| 110720 | StandDamageDeathExLargeBlowLand_F | 6 |  |
| 110010 | GroundDeathLoop_F | 4 |  |
| 110400 | StandDamageDeathLargeBlowStart_F | 4 |  |
| 110420 | StandDamageDeathLargeBlowLand_F | 4 |  |
| 110500 | StandDamageDeathLargePound | 4 |  |
| 110001 | GroundDeathStart_B | 2 |  |
| 112000 | FallDeathDmgStartF | 2 |  |
| 112020 | LandFallDeathDmgF | 2 |  |
| 112700 | AirDamageDeathExLargeBlowStart_F | 1 |  |
| 112720 | AirDamageDeathExLargeBlowLand_F | 1 |  |
| 112701 | AirDamageDeathExLargeBlowStart_B | 1 |  |
| 112721 | AirDamageDeathExLargeBlowLand_B | 1 |  |

## 不算应对的动作

下面这些类别不作为应对（按防御键里只有上面列的按防御、松手两组有用；雷类的接雷、送回、地上被电都已列在上面）。完整的表见 `research/ground_truth/engine/wolf_animations.md`。

| 类别 | 种数 | 日志里开始次数 |
|---|---|---|
| 按防御键（guard_input） | 17 | 2472 |
| 忍杀（deathblow） | 25 | 108 |
| 最终忍杀（final_deathblow） | 6 | 28 |
| 复活（revival） | 6 | 86 |
| 道具（item） | 5 | 98 |
| 起身（recovery） | 1 | 1 |
| 移动（movement） | 62 | 3251 |
| 非战斗（non_combat） | 33 | 8660 |
| 不清楚（unknown） | 1 | 2 |
