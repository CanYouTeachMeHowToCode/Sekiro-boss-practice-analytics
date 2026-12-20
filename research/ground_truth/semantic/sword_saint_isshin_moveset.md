# 剑圣 苇名一心(芦苇地):网站招式表(第 5 步,待你审核)

2026-12-10 补丁(你定的):3075 成为“弱弹竖砍”;第 2、3 阶段的 a100 3011 从“拼刀反斩”分出去,成为“拼刀反斩（剑）”,“拼刀反斩”只留第 1 阶段。这三行是手工改的:第 5 步的表记的是从旧招式表改过来的那一次,种子写好后 `review` 不再重新生成。

由 `scripts/ai/boss_moveset.py` 生成。招式、名字和阶段来自你批准的动作表 `sword_saint_isshin_actions.md`;文字规则是你定的(2026-12-07, 沿用义父的规则):保留的招只改和新定义冲突的地方,你定过的应对写进去,标“建议”的不写。

审核:`python -I research/ground_truth/scripts/ai/catalog_review.py 8765 sword_saint_isshin_moveset`。全部通过后,`boss_moveset.py sword_saint_isshin seed` 才会写进 `backend/seed/bosses.json`。

| | 合计 | |
|---|---|---|
| 行数 | 55 | 0 |
| 审核 ✅ 通过 | 55 | 0 |
| 审核 ❌ 不通过 | 0 | 0 |
| 审核 ☐ 待审核 | 0 | 0 |

| 招式 | 审核 | 理由 | 中文名 | 英文名 | 类型 | 阶段 | 内容 | 依据 |
|---|---|---|---|---|---|---|---|---|
| slash-combo | ✅ | 你在对话里定的(2026-12-08) | 连斩 | Slash Combo | 改名 combo | 1 | **原名** 三至四连击 / Three-to-Four Hit Combo<br>**接收** 网站原来的“三至四连击”(three-to-four-hit-combo)这一行和它的手动记录<br>**描述(不变)** 一连串主要斩击，每击之间有停顿。 / A series of main slashes with delays between hits.<br>**应对(不变)** 逐一弹开；他砍完后会露出破绽，可以快速攻击两下。 / Deflect each hit; once he finishes slashing he's open for a quick two hits. | Fandom 的 Three-hit combo;连斩是 3000 → 3001 → 3002 三刀 |
| perilous-thrust | ✅ | 你在对话里定的(2026-12-08) | 危·突刺 | Perilous Thrust | 改名 thrust | 1 | **原名** 突刺 / Thrust<br>**接收** 网站原来的“突刺”(thrust)这一行和它的手动记录<br>**描述(不变)** 有明显预兆的突刺攻击。 / A telegraphed thrust attack.<br>**应对(不变)** 识破——看到预兆后很容易反应。 / Mikiri Counter - easy to react to once telegraphed. | Fandom 对到 Perilous Thrust (phase 1);原文“预告明显,识破” |
| slash-into-thrust | ✅ | 你在对话里定的(2026-12-08) | 横砍（接突刺危） | Horizontal Slash (Into Perilous Thrust) | 新增 combo | 1 | **状态** 新增 | — |
| double-slash | ✅ | 你在对话里定的(2026-12-08) | 二连斩 | Double Slash | 新增 combo | 1、2、3 | **状态** 新增 | — |
| iai-perilous-sweep | ✅ | 你在对话里定的(2026-12-08) | 居合下段危 | Iai Perilous Sweep | 新增 sweep | 1 | **状态** 新增 | — |
| dashing-slash | ✅ | 你在对话里定的(2026-12-08) | 冲刺横砍 | Dashing Horizontal Slash | 新增 combo | 1 | **状态** 新增 | — |
| mangetsu | ✅ | 你在对话里定的(2026-12-08) | 满月斩（下段蓄力剑气横扫） | Mangetsu (Charged Sword-Wave Sweep) | 改名 ranged | 1 | **原名** 蓄力横向剑气 / Charged Attack, Horizontal Force Wave<br>**接收** 网站原来的“蓄力横向剑气”(charged-horizontal-force-wave)这一行和它的手动记录<br>**描述(不变)** 旋转挥刀，放出一道巨大的环形剑气。 / Swings in a spinning motion, causing a large circular force wave.<br>**前摇(不变)** 收刀入鞘，蓄力。 / Sheathes his sword and charges the attack.<br>**应对(不变)** 等待，在他开始挥动手臂时立刻弹刀；或者冲刺跳向他，再踩他的头跳起。 / Wait, then deflect as soon as he begins moving his arm, or sprint and jump toward him, then jump again onto his head. | 你定的(2026-12-07):蓄力横向剑气就是满月斩 |
| ichimonji-double | ✅ | 你在对话里定的(2026-12-08) | 一文字二连 | Ichimonji Double | 保留 overhead | 1 | **原名** 一字斩·二连 / Ichimonji Double<br>**描述(不变)** 连续两次下劈。 / Performs a double overhead strike.<br>**前摇(不变)** 举刀摆出架势。 / Raises his blade into a ready stance.<br>**应对(不变)** 闪避或防御；也可以向侧面躲开。弹开第一击会让他硬直，但他接着会发动一记剑气类攻击，所以闪避或防御更稳妥。 / Dodge or block; the attack can also be sidestepped. Deflecting the first strike staggers him, but he follows up with a force-wave attack, so dodging or blocking is safer. | — |
| ichimonji-follow-up | ✅ | 你在对话里定的(2026-12-08) | 一文字后续 | Ichimonji Follow-up | 新增 overhead | 1 | **状态** 新增 | — |
| ichimonji-double-phases-2-3 | ✅ | 你在对话里定的(2026-12-08) | 一文字二连（二/三阶段） | Ichimonji Double (Phases 2-3) | 新增 overhead | 2、3 | **状态** 新增 | — |
| leaping-slam-follow-up | ✅ | 你在对话里定的(2026-12-08) | 跳跃砸击后续 | Leaping Slam Follow-up | 新增 combo | 2、3 | **状态** 新增 | — |
| spear-smash | ✅ | 你在对话里定的(2026-12-08) | 挥矛下砸 | Spear Smash | 新增 overhead | 2、3 | **状态** 新增 | — |
| spear-retrieval-spin | ✅ | 你在对话里定的(2026-12-08) | 取枪回旋斩（第二阶段开场） | Spear Retrieval Spin (Phase 2 Opening) | 新增 combo | 2 | **状态** 新增 | — |
| distance-slash | ✅ | 你在对话里定的(2026-12-08) | 远距离斩击 | Distance Slash | 保留 combo | 1 | **描述(不变)** 如果玩家离得很远或正在使用道具，他会迅速冲过来斩击。 / If the player is far away or using an item, he quickly dashes in and slashes.<br>**应对(不变)** 保持足够的距离，以便及时反应。 / Maintain enough distance to react in time. | — |
| side-on-slash | ✅ | 你在对话里定的(2026-12-08) | 侧身横砍 | Side-On Horizontal Slash | 新增 combo | 1 | **状态** 新增 | — |
| turning-slash | ✅ | 你在对话里定的(2026-12-08) | 转身横砍 | Turning Horizontal Slash | 新增 combo | 1 | **状态** 新增 | — |
| left-side-slash | ✅ | 你在对话里定的(2026-12-08) | 左侧横砍 | Left-Side Horizontal Slash | 新增 combo | 1 | **状态** 新增 | — |
| clash-perilous-thrust | ✅ | 你在对话里定的(2026-12-08) | 拼刀后突刺危 | Perilous Thrust After a Clash | 新增 thrust | 1 | **状态** 新增 | — |
| dashing-strike | ✅ | 你在对话里定的(2026-12-08) | 冲刺斩 | Dashing Strike | 新增 combo | 1 | **状态** 新增 | — |
| dashing-strike-cross | ✅ | 你在对话里定的(2026-12-08) | 冲刺斩后续十字斩 | Cross Slash After the Dashing Strike | 新增 combo | 1 | **状态** 新增 | — |
| dragon-flash | ✅ | 你在对话里定的(2026-12-08) | 秘传·龙闪 | Dragon Flash | 保留 ranged | 1 | **描述(不变)** 向下斩击放出一道剑气，短暂延迟后再放出第二道。 / Strikes downward launching a force wave, followed by a second wave after a short delay.<br>**前摇(不变)** 收刀入鞘摆出架势，刀柄上闪过一道光。 / Sheathes his sword and readies a stance; a glint shows on the hilt.<br>**应对(不变)** 弹开第一道剑气，然后闪避第二道。 / Deflect the first wave, then dodge the second.<br>**常见失误(不变)** 防御剑气而不是弹开——防御仍然会受到伤害。 / Blocking the waves instead of deflecting them - blocked waves still leak damage. | — |
| counter-slash | ✅ | 你在对话里定的(2026-12-10) | 拼刀反斩 | Counter Slash | 新增 counter | 1 | **状态** 新增 | 第 2、3 阶段的 a100 3011 分出去,成为“拼刀反斩（剑）”(你定,2026-12-10) |
| light-deflect-slash | ✅ | 你在对话里定的(2026-12-08) | 弱弹横砍 | Horizontal Slash (After a Light Deflect) | 新增 counter | 1 | **状态** 新增 | — |
| light-deflect-vertical-slash | ✅ | 你在对话里定的(2026-12-10) | 弱弹竖砍 | Vertical Slash (After a Light Deflect) | 新增 counter | 1 | **状态** 新增 | 3075:原来“不算招式”(2026-12-07),你改定为一招(2026-12-10) |
| hard-deflect-slash | ✅ | 你在对话里定的(2026-12-08) | 强弹横砍 | Horizontal Slash (After a Hard Deflect) | 新增 counter | 1 | **状态** 新增 | — |
| ashina-cross | ✅ | 你在对话里定的(2026-12-08) | 十字斩 | Ashina Cross | 保留 combo | 1 | **原名** 绝技·苇名十字斩 / Ashina Cross<br>**描述(不变)** 向前踏步，快速斩击两次。 / Steps forward with two rapid slashes.<br>**前摇(不变)** 收刀入鞘；短暂延迟后，他向前踏步时手上会闪过一道光。 / Sheathes his sword; after a short delay there is a flash of light at his hand as he steps forward.<br>**应对(不变)** 连续按两次弹刀，中间不要停顿；或者跑远完全躲开。 / Press deflect twice without pausing, or run far away to avoid it entirely. | — |
| rear-turning-slash | ✅ | 你在对话里定的(2026-12-08) | 后侧转身横砍 | Rear Turning Horizontal Slash | 新增 combo | 1 | **状态** 新增 | — |
| cross-cut-short-perilous-sweep | ✅ | 你在对话里定的(2026-12-08) | 十字斩前变招下段危 | Perilous Sweep (Ashina Cross Cut Short) | 改名 sweep | 1 | **原名** 苇名十字斩（取消） / Ashina Cross Cancel<br>**接收** 网站原来的“苇名十字斩（取消）”(ashina-cross-cancel)这一行和它的手动记录<br>**原类型** combo<br>**描述(改前)** 如果他准备苇名十字斩时玩家离得很近，他会中断改为快速一击，接一记危·下段横扫。玩家连续弹开他的攻击后，他也会这样做。 / If the player is close when he readies Ashina Cross, he cancels it into a quick sword smack followed by a perilous sweep. He also does this after the player repeatedly deflects his attacks.<br>**描述(改后)** 如果他准备苇名十字斩时玩家离得很近，他会中断改为快速一击，接一记危·下段横扫。 / If the player is close when he readies Ashina Cross, he cancels it into a quick sword smack followed by a perilous sweep.<br>**应对(不变)** 弹开第一击，然后跳起踩他。 / Deflect the initial hit, then jump and stomp. | 原文“靠近时取消十字斩,先快速一击再接危·下段”;3077 在 0.37 秒一击、0.50 秒出危、1.27 秒下段;描述:删掉第二句“玩家连续弹开他的攻击后也会这样做”(你定,2026-12-07):AI 只在他准备十字斩 3072、你在约 3 米内时出 3077,拼刀后的选项里没有它;日志里 11 次都紧跟 3072 |
| slash-combo-phases-2-3 | ✅ | 你在对话里定的(2026-12-08) | 连斩（二/三阶段） | Slash Combo (Phases 2-3) | 新增 combo | 2、3 | **状态** 新增 | — |
| powerful-shot | ✅ | 你在对话里定的(2026-12-08) | 强力射击 | Powerful Shot | 新增 ranged | 2、3 | **状态** 新增 | — |
| leaping-slam | ✅ | 你在对话里定的(2026-12-08) | 跳跃砸击 | Leaping Slam | 保留 overhead | 2、3 | **描述(不变)** 玩家离得很远或正在使用道具时，他会跃起用长枪砸下，之后接一记挥刀或枪击。 / When far away or the player is using an item, he leaps and slams with his spear, followed by a sword strike or gunshots.<br>**前摇(不变)** 用长枪砸下前会先跃到空中。 / Leaps into the air before slamming down with his spear.<br>**应对(不变)** 弹开这一砸，然后反击。 / Deflect the slam, then counter-attack. | — |
| quad-shot | ✅ | 你在对话里定的(2026-12-08) | 四连火铳射击 | Quad Shot | 保留 ranged | 2、3 | **原名** 四连射击 / Quad Shot<br>**描述(不变)** 在远处快速开几枪，然后用长枪大幅突刺。最后一发子弹会稍有延迟。 / At a distance, fires several rapid pistol shots followed by a large thrust from the spear. The last bullet is slightly delayed.<br>**前摇(不变)** 掏出手枪。 / Pulls out a pistol.<br>**应对(不变)** 学会弹开子弹，然后识破接下来的突刺；如果是横扫，就跳起攻击。只防御子弹会受到大量躯干伤害。 / Learn to deflect the shots, then Mikiri counter the following thrust or jump-attack if it's a sweep. Simply blocking the bullets damages posture heavily.<br>**常见失误(不变)** 漏掉稍有延迟的最后一发子弹，可能会被打破躯干。 / Missing the slightly delayed last bullet, which can break your posture. | — |
| retreating-sweep | ✅ | 你在对话里定的(2026-12-08) | 后撤横扫 | Retreating Sweep | 保留 sweep | 2、3 | **描述(不变)** 向后跃到空中并用长枪横扫，常在玩家连续几次攻击被他防住后出现。出招非常快。 / Leaps backward into the air and sweeps with his spear, often following several blocked player attacks. Comes out very quickly.<br>**前摇(不变)** 向后跃到空中。 / Leaps backward into the air.<br>**应对(不变)** 弹刀，或者迅速向前闪避白打一下。 / Deflect, or quickly dodge forward for a free hit. | — |
| lightning-sweep | ✅ | 你在对话里定的(2026-12-08) | 雷电横扫 | Lightning Sweep | 改名 lightning | 3 | **原名** 雷枪大横扫 / Large Sweep with Lightning-Covered Spear<br>**接收** 网站原来的“雷枪大横扫”(lightning-spear-sweep)这一行和它的手动记录<br>**描述(不变)** 用缠着雷电的长枪大幅横扫。 / A large swing with the spear covered in lightning.<br>**应对(不变)** 他使用这招时贴近并跳起，把雷电直接返还给他，能造成大量体力和躯干伤害，还能白打一轮。 / Get close when he does this and jump to deflect it directly back at him for big vitality and posture damage, plus a flurry of free hits. | 原文“长矛裹着雷大横扫”;3055 是后撤横扫在第 3 阶段带雷的版本 |
| perilous-thrust-phases-2-3 | ✅ | 你在对话里定的(2026-12-08) | 危·突刺（二/三阶段） | Perilous Thrust (Phases 2-3) | 新增 thrust | 2、3 | **状态** 新增 | — |
| perilous-sweep-phases-2-3 | ✅ | 你在对话里定的(2026-12-08) | 危·下段（二/三阶段） | Perilous Sweep (Phases 2-3) | 新增 sweep | 2、3 | **状态** 新增 | — |
| close-leaping-stab | ✅ | 你在对话里定的(2026-12-08) | 近距离跳跃戳击 | Close-Range Leaping Stab | 新增 thrust | 2、3 | **状态** 新增 | — |
| counter-slash-sword | ✅ | 你在对话里定的(2026-12-10) | 拼刀反斩（剑） | Counter Slash (Sword) | 新增 counter | 2、3 | **状态** 新增 | a100 3011:原来和第 1 阶段的 3060 算同一招“拼刀反斩”,你改定为两招(2026-12-10) |
| counter-slash-sword-spear | ✅ | 你在对话里定的(2026-12-08) | 拼刀反斩（剑+矛） | Counter Slash (Sword + Spear) | 新增 counter | 2、3 | **状态** 新增 | — |
| counter-slash-spear | ✅ | 你在对话里定的(2026-12-08) | 拼刀反斩（矛） | Counter Slash (Spear) | 新增 counter | 2、3 | **状态** 新增 | — |
| thrust-spear-pull | ✅ | 你在对话里定的(2026-12-08) | 突刺后拉矛 | Spear Pull After the Thrust | 新增 combo | 2、3 | **状态** 新增 | — |
| floating-passage-spear | ✅ | 你在对话里定的(2026-12-08) | 飞渡浮舟（长矛） | Floating Passage (Spear) | 新增 combo | 2、3 | **状态** 新增 | — |
| mangetsu-phases-2-3 | ✅ | 你在对话里定的(2026-12-08) | 满月斩（二/三阶段） | Mangetsu (Phases 2-3) | 新增 ranged | 2、3 | **状态** 新增 | — |
| pursuing-slash | ✅ | 你在对话里定的(2026-12-08) | 追击横砍 | Pursuing Horizontal Slash | 新增 combo | 2、3 | **状态** 新增 | — |
| lightning-cleave | ✅ | 你在对话里定的(2026-12-08) | 雷电下劈 | Lightning Cleave | 改名 lightning | 3 | **原名** 雷电强化下劈 / Lightning-Enhanced Overhead Attacks<br>**接收** 网站原来的“雷电强化下劈”(lightning-overhead)这一行和它的手动记录<br>**描述(不变)** 附带雷电伤害的大幅度下劈。 / Large overhead attacks with added lightning damage.<br>**应对(不变)** 可以弹刀，但时机很难把握。 / Can be deflected, though the timing is difficult. | 原文“带雷的大幅度下劈”;3056 是跳跃砸击带雷的版本,wiki 名 Lightning Cleave |
| dragon-flash-two-shockwaves | ✅ | 你在对话里定的(2026-12-08) | 龙闪：双剑气波 | Dragon Flash (phase 3: two shockwaves) | 改名 ranged | 3 | **原名** 蓄力双重剑气 / Charge Attack, Double Projected Force<br>**接收** 网站原来的“蓄力双重剑气”(charged-double-projected-force)这一行和它的手动记录<br>**描述(不变)** 斩击两次，每次放出一道圆盘状剑气。弹开剑气不会影响他的躯干。 / Makes two slashes that each launch a force disc. Deflecting the discs does not affect his posture.<br>**前摇(不变)** 收刀入鞘，蓄力。 / Sheathes his sword and charges the attack.<br>**应对(不变)** 如果没有正确弹开，剑气会穿透防御造成伤害，不过这招很容易闪避。 / The discs deal damage through block if not deflected properly, but the attack is easy to dodge. | 原文“挥两刀,每刀放出一道剑气”;3090 在 1.47 秒、2.27 秒各一刀,各放一对飞行物;Fandom 的 Dragon Flash (phase 3: two shockwaves) |
| long-range-wind-attack | ✅ | 你在对话里定的(2026-12-08) | 远距离风压攻击 | Long Range Wind Attack | 删掉 — | — | — | 和秘传·龙闪是同一招(你定,2026-12-07)。旧的手动记录归龙闪 |
| close-range-full-screen-sweep | ✅ | 你在对话里定的(2026-12-08) | 近距离全屏横扫 | Close Range Full Screen Sweep | 删掉 — | — | — | 和满月斩是同一招(你定,2026-12-07)。旧的手动记录归满月斩 |
| lightning-slash | ✅ | 你在对话里定的(2026-12-08) | 雷电斩 | Lightning Slash | 删掉 — | — | — | 一心的雷只有雷电横扫和雷电下劈两招(你定,2026-12-07)。分不出是哪一招,旧的手动记录改成“不确定” |
| distance-slash-phase-3 | ✅ | 你在对话里定的(2026-12-08) | 远距离斩击（第三阶段） | Distance Slash (Phase 3) | 删掉 — | — | — | 新动作表里没有对得上的招(你定删掉,2026-12-07)。旧的手动记录改成“不确定” |
| tomoe-mortal-blade-slash | ✅ | 你在对话里定的(2026-12-08) | 黑色不死斩斩击 | Black Mortal Blade Slash | 搬走 — | — | — | 搬到巴流 苇名弦一郎,成为“不死斩”;手动记录跟着走 |
| tomoe-deaths-thrust | ✅ | 你在对话里定的(2026-12-08) | 死亡突刺 | Death's Thrust | 搬走 — | — | — | 搬到巴流 苇名弦一郎,成为“跃起后危·突刺”;手动记录跟着走 |
| tomoe-floating-passage | ✅ | 你在对话里定的(2026-12-08) | 绝技·飞渡浮舟 | Floating Passage | 搬走 — | — | — | 搬到巴流 苇名弦一郎,成为“绝技·飞渡浮舟”;手动记录跟着走 |
| tomoe-perilous-attack-follow-up | ✅ | 你在对话里定的(2026-12-08) | 危攻击后续追击 | Perilous Attack Follow Up | 搬走 — | — | — | 搬到巴流 苇名弦一郎,成为“跳劈后续(突刺危/下段危/上挑)”;手动记录跟着走 |
| tomoe-perilous-grab | ✅ | 你在对话里定的(2026-12-08) | 危·投技 | Perilous Grab | 搬走 — | — | — | 搬到巴流 苇名弦一郎,成为“危·投技”;手动记录跟着走 |
