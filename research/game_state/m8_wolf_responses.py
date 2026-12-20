"""Wolf's responses for M8 (research/failure_attribution/plan_m8.md): each response, the rule that gives it and every
animation of his it is read from, as analysis/sekiro_analysis/gamelog/responses.py does it, with how often each animation
started in the local logs (research/ground_truth/engine/wolf_animations.csv, the step-1 table).

Usage: python -I m8_wolf_responses.py <out.md>
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "analysis"))
sys.path.insert(0, str(HERE))
from sekiro_analysis.gamelog import fights, responses as R  # noqa: E402
import wolf_animations as WA  # noqa: E402

TABLE = REPO / "research/ground_truth/engine/wolf_animations.csv"


def main():
    rows = {int(r["anim"]): r for r in csv.DictReader(open(TABLE, encoding="utf-8"))}
    by_class = defaultdict(list)
    for a, r in rows.items():
        by_class[r["proposed"]].append(a)

    def table(anims, note=lambda a: ""):
        out = ["| 动画 | 状态名 | 日志里开始次数 | 说明 |", "|---|---|---|---|"]
        for a in sorted(anims, key=lambda a: -int(rows[a]["starts"]) if a in rows else 0):
            r = rows.get(a)
            out.append(f"| {a} | {r['state'] if r else '（日志里没出现过）'} | {r['starts'] if r else 0} | {note(a)} |")
        return out + [""]

    jump = [a for a in by_class["jump"] if not R.is_landing(a)]
    landing = [a for a in by_class["jump"] if R.is_landing(a)]
    win = {a: f"完美弹开窗口 {w[0]:.3g}–{w[1]:.3g} 秒" if w else "没有完美弹开窗口" for a, w in R.PRESSES.items()}
    md = ["# M8：狼的应对怎么认", "",
          "由 `research/game_state/m8_wolf_responses.py` 从分析代码（`analysis/sekiro_analysis/gamelog/responses.py`）和第 1 步的狼动画分类表生成。"
          "\"日志里开始次数\"是本机 15 份辅助程序日志里这个动画开始的次数（一次动作常常是几个动画接着播，比如出刀和收刀）。这 15 份里有 6 份是同一场天守阁战斗（2026-12-13 发现），所以天守阁常见的动画偏多；分类不受影响。", "",
          "## 顺序", "",
          "每一下按下面的顺序定一个应对：", "",
          "1. **游戏的判定**：这一下碰到狼时（近身攻击在判定开始前 0.1 秒到结束后 0.1 秒内；射击按顺序对到每一发），狼开始了弹开、格挡、识破或接雷的动画，应对就是它。",
          "   - 补按：上一次按防御的窗口已过、又在挨打那一帧补按，游戏按格挡结算、动画却是弹开 → 记**格挡**（注明补按）。",
          f"   - 补按看狼扣的架势（你定的，2026-12-16）：是这一招 AtkStam 折算后的 {R.GUARDED[0]:g}–{R.GUARDED[1]:g} 倍记格挡，{R.DEFLECTED[0]:g}–{R.DEFLECTED[1]:g} 倍仍是弹开；一点 AtkStam 扣多少架势，每份日志用普通弹开的中位数校准（至少 {R.CALIBRATE} 次）。"
          "架势判断不了（狼的架势已经空了，或者日志里普通弹开太少）才看扣血：交了护身符的存档补按会掉格挡的血；没交护身符时格挡不掉血，就认不出来（记弹开）。",
          "   - 死亡盖住判定：这一下把狼打死、防御窗口还开着、这一招带完美弹开挡不住的非物理伤害、不是危字攻击 → 记**弹开**（注明死亡盖住了判定）。",
          "   - 举着刀被打崩（`DeflectGuardBreak`）→ 记**格挡**，结果加\"被打崩\"。",
          f"   - 招式雷反（樱舞）：狼最后的动作是战技，雷碰到他但没掉血，随后 Boss 被反回去的雷击中（狼用任何方式把雷扔回去后 {fights.SENT_WITHIN:g} 秒内，Boss 一帧掉了满血的 {fights.REVERSAL_SHARE:.0%} 以上）→ 记**雷反**（注明招式）。只有受击叠加层不算。",
          "2. **狼在做什么**：没有判定时，看这一下到来之前（到碰到为止；没碰到时到判定结束，射击到大约飞到的时刻）狼**最后开始**的那个动作："
          f"垫步（判定开始前 {R.STEP_LEAD} 秒内）、跳（{R.JUMP_LEAD} 秒内起跳且判定开始前没落地）、义手忍具（{R.TOOL_LEAD} 秒内）、"
          f"战技（{R.ATTACK_LEAD} 秒内）、进攻（{R.ATTACK_LEAD} 秒内）、举刀没挡到（{R.GUARD_LEAD} 秒内按防御且判定开始前没松手）。只看最后一个动作：它过期了、或者是移动、落地、松开防御、识破反击这类动作，就没有应对，不会退回去用更早的动作；"
          "弹开、格挡和待机不打断举着的刀。判定开始之后才开始的动作也算（判定期间垫步、按防御），挨打那一帧才开始的不算（来不及了）；被前一下打中之后，之前的动作不再算数。",
          "3. 都没有：**没观察到应对**。判定自相矛盾（同一下有两种判定）：**看不出来**。",
          "4. 分类表里没有的狼动画（新版本或没见过的动作）出现在这一下附近时，这一下注明\"未知动画\"，测量时单独统计。", "",
          "每一下另记按键证据：最后一次按防御是哪一种（第几次连按）、离挨打多久、完美弹开窗口还开着没有。"
          f"弹开、格挡动画里有一段 0.3 秒（力度小和中的从 0 秒起，大的从 0.4 秒起，特大的从 1.0 秒起；弹开飞行物和拼刀演出没有），这时再按播的是叠加层 `AddHardDeflectGuard`（{R.REPRESS}），它自己带 {R.PRESSES[R.REPRESS][1]:g} 秒窗口；"
          "这一段结束时，游戏凭这次按键自动举刀（多为 50203002），不是又按了一次，所以按键时刻算叠加层开始的时刻。"
          "它只作按键证据，不算\"举刀没挡到\"这个应对（你定，2026-12-13）。", ""]
    md += ["## 弹开（游戏判定）", "", "完美弹开。Repartition（拼刀演出）也是弹开，结果多记\"双方震开\"；`StandDeflectHardMinimum` 是弹开飞行物；"
           "`HardDeflectDmgLarge` 是补按时的带伤害弹开（按补按规则记格挡）。", "",
           "完美弹开正好打空 Boss 的架势时，播的不是上面这些：`HardDeflectStagger`，或者直接接忍杀的 `…510100`（它仍是忍杀动画）。"
           "`…510100` 只在三个条件都满足时，算它对上的那一下的弹开：完美弹开窗口开着、正好对上一下已经到达的近身攻击、那一下还没有别的判定也没打中你。"
           "两种都注明“打空架势”（`broke`）（你定，2026-12-13）。", ""]
    md += table(by_class["deflect"], lambda a: "Repartition，双方震开" if a in R.REPARTITION else
                ("补按时出现，记格挡" if a == 50130300 else ("弹开飞行物" if a == 50130000 else "打空 Boss 架势" if a in R.STAGGERS else "")))
    md += ["## 格挡（游戏判定）", "", "没弹准：交了护身符会掉血（一心的 3003 例外，格挡本来就不掉血）。举着刀被打崩也算格挡。不管防御是刚按的、按住多久（长按），还是连按后窗口过了，游戏都一样结算：狼的架势扣弹开的 2 倍，Boss 播被格挡的反应（2026-12-16 按你说的核对，两份存档和测试者A的日志里 212 下近身格挡，没有一次播被弹开的反应）。", ""]
    md += table(by_class["guard"] + sorted(R.GUARD_BREAKS), lambda a: "防御被打崩，结果加被打崩" if a in R.GUARD_BREAKS else
                ("Repartition 的格挡版，双方震开" if a in R.REPARTITION else ""))
    md += ["## 识破（游戏判定）", "", "原地垫步碰上危字突刺后的识破反击，前缀随 Boss 不同；`…511100` 是识破后直接忍杀。", ""]
    md += table(by_class["mikiri"])
    md += ["## 雷反（游戏判定）", "", "在空中接住雷就算雷反，不管有没有反回去；反回去时会接着播\"送回\"的动画，没反回去落地会被电（那是受击）。", ""]
    md += table(sorted(fights.CHARGE_ANIMS), lambda a: "接住雷")
    md += table(sorted(fights.SEND_ANIMS), lambda a: "送回去（雷反成功的证据，不单独算应对）")
    md += ["## 垫步", "", f"判定开始前 {R.STEP_LEAD} 秒内开始的垫步。原地垫步碰上危字突刺会变成识破（看上面）。", ""]
    md += table(by_class["step"])
    md += ["## 跳", "", f"判定开始前 {R.JUMP_LEAD} 秒内起跳、判定开始前还没落地。空中踢、踩头也算跳。", ""]
    md += table(jump + by_class["jump_kick"], lambda a: "空中踢 / 踩头" if a in by_class["jump_kick"] else "起跳")
    md += ["落地的动画不算起跳，只用来判断\"已经落地了\"：", ""]
    md += table(landing, lambda a: "落地")
    md += ["## 义手忍具", "", f"判定开始前 {R.TOOL_LEAD} 秒内用的义手忍具。按动画编号段分是哪一种：704 段是手里剑（你确认），其他 9 段等以后用到再定名。", ""]
    md += table(by_class["prosthetic"], lambda a: f"{R.wolf_classes()[a][2]} 段：手里剑" if R.wolf_classes().get(a, (0, 0, 0))[2] == 704 else "")
    md += ["## 战技", "", f"判定开始前 {R.ATTACK_LEAD} 秒内用的战技（你定的，2026-12-16：单独一类，状态名含 SpecialAttack）。"
           "按动画编号段记是哪一种，比如 1103 是樱舞；樱舞把雷打回去照旧记雷反（注明招式）。", ""]
    md += table(by_class["combat_art"], lambda a: f"{R.wolf_classes()[a][2]} 段")
    md += ["## 进攻", "", f"判定开始前 {R.ATTACK_LEAD} 秒内你在出刀，或者你的刀刚被它弹开（你定的，12-09 测试录像 5:03.1）。", ""]
    md += table(by_class["own_attack"], lambda a: "你的攻击")
    md += table(by_class["own_attack_deflected"], lambda a: "你的刀被弹开 / 挡住")
    md += ["## 举刀没挡到", "", f"判定开始前 {R.GUARD_LEAD} 秒内按了防御、判定开始前没松手，游戏却没给弹开、格挡、识破的判定（你定的，12-09 测试录像 5:58.0）。"
           "多数是没够到你；碰到了却没判定的很少（危字攻击挡不住、挨打那一帧补按、可能从侧面或背后来）。", "",
           "按防御（每按一次开始一个举起防御的动画，连按时窗口变短，这是连按惩罚；窗口来自狼的动画事件表 TAE 里的 SpEffect 105010）：", ""]
    md += table(sorted(set(R.PRESSES) - {R.REPRESS}), lambda a: win[a])
    md += ["松手（之后就不算举着刀）：", ""]
    md += table(sorted(R.RELEASES), lambda a: "松开防御")
    md += ["## 碰到了的证据（定结果用，不是应对）", "", "受击、被打崩、被抓、死亡的动画说明这一下碰到了狼（叠加层也算，比如樱舞时的 `AddDamageStart_F`）；掉血、被打崩、死亡从狼的血和事件来。"
           "地上被雷电到（`GroundDamageElectricShock*`）算受击。", ""]
    for cls in ("hit", "posture_break", "grabbed", "death"):
        md += [f"**{WA.CLASSES[cls][0]}**", ""]
        md += table(by_class[cls] + ([a for a in R.SHOCK] if cls == "hit" else []),
                    lambda a: "雷电（地上）" if a in R.SHOCK else ("防御被打崩（算格挡）" if a in R.GUARD_BREAKS else ""))
    rest = [c for c in WA.CLASSES if c not in ("deflect", "guard", "mikiri", "step", "jump", "jump_kick", "prosthetic", "combat_art", "own_attack",
                                              "own_attack_deflected", "hit", "posture_break", "grabbed", "death", "lightning")]
    md += ["## 不算应对的动作", "", "下面这些类别不作为应对（按防御键里只有上面列的按防御、松手两组有用；雷类的接雷、送回、地上被电都已列在上面）。完整的表见 "
           "`research/ground_truth/engine/wolf_animations.md`。", "", "| 类别 | 种数 | 日志里开始次数 |", "|---|---|---|"]
    for c in rest:
        if by_class.get(c):
            md.append(f"| {WA.CLASSES[c][0]}（{c}） | {len(by_class[c])} | {sum(int(rows[a]['starts']) for a in by_class[c])} |")
    Path(sys.argv[1]).write_text("\n".join(md) + "\n", encoding="utf-8")
    print("wrote", sys.argv[1])


if __name__ == "__main__":
    main()
