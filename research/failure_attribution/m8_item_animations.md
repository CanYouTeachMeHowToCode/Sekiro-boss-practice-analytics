# M8：狼的道具动画补充（plan_m8.md 第 28 条，2026-12-17）

你定的：除了归佛，只狼能用的所有道具的动画都进狼的动作表，类别都是“道具”。原来表里已有 42 个道具动画（站着、蹲着用的那些），这次补上 **37 个**，都是以前被“场景”规则（游泳、潜水、挂墙、贴墙、鬼佛、望远镜、幻廊之铃）去掉的。

**道具怎么查到的**：游戏的道具参数（EquipParamGoods）里每个道具有一个“使用动作类型”（goodsUseAnim）；狼的行为脚本（c0000_transition.hks 的 BEH_A_ITEM_USE）按这个类型决定播哪个动画。把两者连起来，就知道每个动画是哪些道具在用。道具名取自游戏的中文和英文文本。同一个类型下的道具都列出来了，其中有的不一定能在 Boss 战里用（比如钱袋、米）。

| 动画 | 状态名 | 什么时候 | 用的道具 |
|---|---|---|---|
| 250030 | SwimItemGourdDrink | 游泳 | 红色干枯歪嘴葫芦（Withered Red Gourd）、紫斑歪嘴葫芦（Mottled Purple Gourd）、绿苔歪嘴葫芦（Green Mossy Gourd）、伤药葫芦（Healing Gourd） |
| 250031 | SwimItemGourdDrinkRepeat | 游泳 | 红色干枯歪嘴葫芦（Withered Red Gourd）、紫斑歪嘴葫芦（Mottled Purple Gourd）、绿苔歪嘴葫芦（Green Mossy Gourd）、伤药葫芦（Healing Gourd） |
| 250035 | SwimItemGourdDrinkEmpty | 游泳 | 红色干枯歪嘴葫芦（Withered Red Gourd）、紫斑歪嘴葫芦（Mottled Purple Gourd）、绿苔歪嘴葫芦（Green Mossy Gourd）、伤药葫芦（Healing Gourd） |
| 250036 | SwimItemGourdDrinkRepeatEmpty | 游泳 | 红色干枯歪嘴葫芦（Withered Red Gourd）、紫斑歪嘴葫芦（Mottled Purple Gourd）、绿苔歪嘴葫芦（Green Mossy Gourd）、伤药葫芦（Healing Gourd） |
| 250040 | DiveItemGourdDrink | 潜水 | 红色干枯歪嘴葫芦（Withered Red Gourd）、紫斑歪嘴葫芦（Mottled Purple Gourd）、绿苔歪嘴葫芦（Green Mossy Gourd）、伤药葫芦（Healing Gourd） |
| 250041 | DiveItemGourdDrinkRepeat | 潜水 | 红色干枯歪嘴葫芦（Withered Red Gourd）、紫斑歪嘴葫芦（Mottled Purple Gourd）、绿苔歪嘴葫芦（Green Mossy Gourd）、伤药葫芦（Healing Gourd） |
| 250045 | DiveItemGourdDrinkEmpty | 潜水 | 红色干枯歪嘴葫芦（Withered Red Gourd）、紫斑歪嘴葫芦（Mottled Purple Gourd）、绿苔歪嘴葫芦（Green Mossy Gourd）、伤药葫芦（Healing Gourd） |
| 250046 | DiveItemGourdDrinkRepeatEmpty | 潜水 | 红色干枯歪嘴葫芦（Withered Red Gourd）、紫斑歪嘴葫芦（Mottled Purple Gourd）、绿苔歪嘴葫芦（Green Mossy Gourd）、伤药葫芦（Healing Gourd） |
| 250700 | ItemRedoBell | 站着 | 幻廊之铃（Illusive Hall Bell） |
| 250701 | ItemRedoBellReturn | 站着 | 幻廊之铃（Illusive Hall Bell） |
| 251440 | HangItemStone | 挂在边缘 | 灰烬团（Fistful of Ash）、油（Oil） |
| 251441 | HangFootHoldItemStone | 挂在边缘、脚踩着墙 | 灰烬团（Fistful of Ash）、油（Oil） |
| 251460 | CoverActionItemStone_L | 贴墙 | 灰烬团（Fistful of Ash）、油（Oil） |
| 251461 | CoverActionItemStone_R | 贴墙 | 灰烬团（Fistful of Ash）、油（Oil） |
| 252260 | CoverActionItemPottery_L | 贴墙 | 陶片（Ceramic Shard） |
| 252261 | CoverActionItemPottery_R | 贴墙 | 陶片（Ceramic Shard） |
| 251500 | ItemReturnStatue | 站着 | 归佛（Homeward Idol） |
| 251510 | CrouchItemReturnStatue | 蹲着 | 归佛（Homeward Idol） |
| 251530 | SwimItemReturnStatue | 游泳 | 归佛（Homeward Idol） |
| 251540 | DiveItemReturnStatue | 潜水 | 归佛（Homeward Idol） |
| 251550 | AgingItemReturnStatue | Aging 状态 | 归佛（Homeward Idol） |
| 251700 | ItemStoneStatue | 站着 | 襁褓地藏（Bundled Jizo Statue）、阵左的襁褓地藏（Jinza's Jizo Statue）、钟鬼（Bell Demon）、龙胤露滴（Dragon's Blood Droplet） |
| 251710 | CrouchItemStoneStatue | 蹲着 | 襁褓地藏（Bundled Jizo Statue）、阵左的襁褓地藏（Jinza's Jizo Statue）、钟鬼（Bell Demon）、龙胤露滴（Dragon's Blood Droplet） |
| 10251700 | ItemStoneStatue | 站着 | 襁褓地藏（Bundled Jizo Statue）、阵左的襁褓地藏（Jinza's Jizo Statue）、钟鬼（Bell Demon）、龙胤露滴（Dragon's Blood Droplet） |
| 10251710 | CrouchItemStoneStatue | 蹲着 | 襁褓地藏（Bundled Jizo Statue）、阵左的襁褓地藏（Jinza's Jizo Statue）、钟鬼（Bell Demon）、龙胤露滴（Dragon's Blood Droplet） |
| 251900 | ItemTelescopeStart | 站着 | 寄鹰筒（Nightjar Monocular） |
| 251901 | ItemTelescopeLoop | 站着 | 寄鹰筒（Nightjar Monocular） |
| 251902 | ItemTelescopeEnd | 站着 | 寄鹰筒（Nightjar Monocular） |
| 251910 | CrouchItemTelescopeStart | 蹲着 | 寄鹰筒（Nightjar Monocular） |
| 251911 | CrouchItemTelescopeLoop | 蹲着 | 寄鹰筒（Nightjar Monocular） |
| 251912 | CrouchItemTelescopeEnd | 蹲着 | 寄鹰筒（Nightjar Monocular） |
| 252240 | HangItemPottery | 挂在边缘 | 陶片（Ceramic Shard） |
| 252241 | HangFootHoldItemPottery | 挂在边缘、脚踩着墙 | 陶片（Ceramic Shard） |
| 259440 | HangItemFailed | 挂在边缘 | 用道具失败（道具用不了时的动作，没有具体道具） |
| 259441 | HangFootHoldItemFailed | 挂在边缘、脚踩着墙 | 用道具失败（道具用不了时的动作，没有具体道具） |
| 259460 | CoverActionItemFailed_L | 贴墙 | 用道具失败（道具用不了时的动作，没有具体道具） |
| 259461 | CoverActionItemFailed_R | 贴墙 | 用道具失败（道具用不了时的动作，没有具体道具） |

**没有加的 5 个**：ItemBloodMessage、ItemBloodMessageGhostActivate 和它们的蹲姿版本（711500、711510、711600、711610），以及 ItemDebug0（900030）。游戏里没有任何带名字的道具用这几种动作类型（只狼没有血字留言，Debug 是调试用的），狼用不了。

**同时改的两条规则**（第 28 条）：

- **道具自己的代价不算失败，也不算被打**：夜叉戮糖和夜叉戮之降灵（ItemCandyAttackBuffSacrifice）用后 1.2–1.4 秒把血和架势砍到上限的一半；咬物和臼齿（ItemSuicide，Bite Down、Hidden Tooth）用后约 2.1 秒让狼自己死掉。程序按动画开始后的这个时间段认，中间狼开始了别的动作（比如受击）就不算。掉的血仍然记在“掉血时间点”里，用来和录像对齐。咬物和臼齿是我按同样的道理加的，只从游戏文件里查到了时间，日志里还没见过。
- **“没见过的狼动画”整场都算**：以前只算每一下之前 1 秒内出现的，现在整场战斗里出现的都算，必须是 0。
