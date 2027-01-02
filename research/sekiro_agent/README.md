# Sekiro Agent

English | [简体中文](README.zh-CN.md)

A research program that fights the bosses of *Sekiro: Shadows Die Twice* by itself. On the hardest setting (Kuro's Charm given back, the Demon Bell rung) it has beaten three of them without losing any HP, each at least once.

It reads the fight from the game's memory 120 times a second, works out which blow is coming and when, and presses real keys. Every decision comes from written rules and tables. It uses no machine learning and does not look at the screen.

## Demo

https://github.com/user-attachments/assets/a61396eb-c598-43c0-9522-ca8c38bcb184

Genichiro Ashina in all three phases, on the hardest setting, with nobody at the controls: 3 minutes 8 seconds, no HP lost. The captions were added after the fight, from the program's own log. The player starts muted: turn the sound on to hear each deflect ring. [The full fight is on Bilibili](https://www.bilibili.com/video/BV1Ey2azxEEn/).

## Results

Live fights in which the program walked, defended and attacked by itself, all on the hardest setting, on 31 December 2026 and 1 January 2027:

| Boss | Fights | Won | Won without losing HP | The other fights |
| --- | ---: | ---: | ---: | --- |
| Genichiro, Way of Tomoe | 3 | 3 | 3 | |
| Genichiro Ashina (three phases) | 5 | 4 | 2 | The first was lost. Two more cost HP once each, 163 and 48 of 1,120 |
| Isshin, the Sword Saint (three phases) | 4 | 4 | 1 | HP lost four times in the first fight, once in the second and once in the fourth |

In the first fight against the Way of Tomoe, a person still locked on and gave the last deathblow. So few fights show that the program can win, not how reliably it does. Simulations and replays are not counted here. Every fight is written up with the cause of each HP loss and whether it has been fixed: [Way of Tomoe](A5_PROGRESS.md), [Genichiro Ashina and Isshin](BOSSES.md) (both in Chinese).

## How It Works

In Sekiro, raising the sword just before an ordinary physical attack lands deflects it: no HP is lost, and the attacker's posture suffers. Once his posture breaks, a deathblow ends the phase. So nearly everything depends on the right key at the right moment.

![How it decides. The game is read 120 times a second. The defence asks which blow reaches Wolf, when, and how to answer it. Only when it has nothing to press does the attack ask whether there is time for a strike. Either way one short key press goes back to the game.](figures/loop.en.svg)

1. **Read.** The positions, HP, posture and running animations of the boss and of Wolf, the player's character. Nothing is written to the game.
2. **Predict.** Once an attack has begun, its animation runs like a clock, so the program knows when each of its blows will land. For an arrow, the distance tells. [Tables for each boss](foes.py), made from the game's data and from recorded fights, say how far a blow reaches and how to answer it.
3. **Answer.** Deflect it, step into a thrust, jump over a sweep, step out of what no guard stops, or catch lightning with a combat art. It presses a key only when one is needed: the guard is never held down as a fallback, and no key is mashed.
4. **Attack.** Only while the defence has nothing to press, and only at moments when [the recorded fights](openings.csv) leave Wolf enough time to answer the next blow.
5. **Stay in bounds.** It knows seven keys. It presses nothing unless the game is in front and a boss it knows is there and alive. A second process releases the keys if the program dies.
6. **Check.** After each fight the [website's own analysis](../../analysis/README.md), which knows nothing of the program's plans, reads the recording and says what came of every attack. The same recording can be fed to the program again: the version that fought the third Isshin fight gives the same 202 key presses, each within 2 ms (walking not counted). That is how faults are found, and how a fix is tried before the next live fight.

## Engineering Challenges

**A rule that took three fights.** As Isshin draws his spear he throws Wolf down, then sweeps the spear round for 0.43 s.

![Isshin's spear draw in three fights. Fight 1: Wolf stays down, 6 m away, and is not hit, by luck. Fight 2: he gets up at once, stands 2 m in front of the spear and is hit for 652 of 1,120 HP. Fight 3: he gets up as the sweep begins, is not hit, and strikes three times.](figures/spear.en.svg)

That sweep had never hit Wolf in the recorded fights, so the table held a guess of its length, and the guess was too short. The fight that went wrong showed it. Nothing can hit Wolf for 0.6 s while he gets up, so now he waits for the sweep to begin, gets up through it, and is close enough to strike.

**A test with the same mistake as the program.** The first fight against Genichiro Ashina was lost after 53 seconds. Beneath his attacks runs a standing animation that starts again every two seconds. The program took each start for a new move and dropped the guard it had planned. The replay of older fights had not shown it, because it made the same mistake. Every new boss is now checked against the raw recordings before the first live fight.

**A guard that is perfect for 0.2 s.** Raised earlier than that, it only blocks. Wolf cannot raise it at any moment, not while he strikes or steps for example, and it takes about 28 ms from the key to the raised sword. So every press is planned from when that blow arrived in past fights, and from when Wolf's own animation lets him move.

## Try It Yourself

All it takes is Python 3.10 or newer: no game, no packages, and no key is sent.

```sh
git clone https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics.git
cd Sekiro-boss-practice-analytics
python -m research.sekiro_agent.demo
```

It feeds 150 seconds of a fight that a person played against Isshin to the code that fights live, one sample at a time, and prints what it would press:

```text
time     his attack                                          the answer                       key
 26.4 s  Floating Passage                  blow 1 of 5       deflect                          K
 31.3 s  Floating Passage                  blow 3 of 3       step into it (Mikiri Counter)    L
 37.8 s  Retreating Sweep                                    step forward, past it            W+L
113.0 s  Perilous Sweep                                      jump over it                     J
129.8 s  Lightning Sweep                                     catch it with the Sakura Dance   K+U
```

Add `--zh` for Chinese.

## Limitations

- **It knows more than a player can see.** It reads which animation is running, and for how long. That makes it no fair match for a person, and proves nothing about playing from the screen.
- **Three bosses, one computer.** Every boss needs tables of his own. The program works with version 1.06 of the game on Windows, and has only run on the owner's computer.
- **Few fights.** Some attacks have not come up live yet, and some timings are still estimates.
- **It does not heal or revive.** A person starts every fight.
- **There is no download.** The live program is research code for the owner's own single-player game.

## Future Work

- **Next:** Owl (Father), and ten wins in a row over the Way of Tomoe without losing HP.
- **Playing from the picture.** An initial feasibility study examined 44 instances of Genichiro's double slash (animation 3004) across eight recorded sessions. The next step is to synchronize gameplay footage with decision logs and evaluate whether visual observations alone can identify attacks and interruptions early enough for timely responses, before proceeding to imitation learning.

## Who Did What

The project owner set the goals and the rules: no HP lost, one press per blow, which keys may be pressed. They played the fights that the tables come from, worked out several of the answers in their own play, started and watched every live fight, and decided what counts as passed. AI coding tools wrote nearly all of the code and the documents to those requirements. Claude Code wrote the program that fights today. OpenAI Codex wrote parts of the earlier versions, which pressed nothing, and reviewed the work independently.

## More

- [Boss records](BOSSES.md) and the records of each step: [first key press](A2_PROGRESS.md), [deflects, thrusts and sweeps](A3_PROGRESS.md), [arrows](A4_PROGRESS.md), [its own attacks](A5_PROGRESS.md), [design](ARCHITECTURE.md) (all in Chinese)
- [HISTORY.md](HISTORY.md): the long record in English, from the first offline replay on, with the checks and the tests

The agent is no part of the [website and the companion app](../../README.md) in this repository. The companion app only reads; it never presses a key. This project is not affiliated with FromSoftware or Activision; *Sekiro: Shadows Die Twice* and the footage of it belong to their owners.
