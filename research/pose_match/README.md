# Pose matching: can a human pose model read Genichiro's moves? (feasibility, 2026-11-28)

**Stopped (owner decision, 2026-11-28).** The result below was too weak to go on; move recognition keeps its
references from recordings (V4 M5). Kept as a record, so the idea is not tried again from scratch.

The rendered references (plan B) failed on looks: no textures, no arena, no Wolf in front. Comparing skeletons instead
of pictures removes looks from the comparison: the animation files hold every frame's exact skeleton, so the only
question is whether a pose model finds the boss's joints in a fight recording. This is step 1 of that idea: measure the
pose model on frames whose true skeleton is known.

## Setup

- Pose model: [rtmlib](https://github.com/Tau-J/rtmlib) (Apache-2.0) with YOLOX-x trained on HumanArt (people in art
  and games) and RTMPose-x (body7, the 17 COCO keypoints, 384x288), ONNX on the CPU. Own environment
  (`~/.venvs/sekiro-pose`: rtmlib 0.0.16, onnxruntime 1.23.2), never the research one, whose OpenCV must stay as it is.
- Frames: the 6 dev-menu recordings, 50 frames each (300 frames, 48 attack animations), where the overlay shows one
  attack animation alone (line 1 only) and the lock-on dot is tracked; overlay masked. Around the dot a 1000 px square
  (at 2560x1440); the person box holding the dot is kept.
- Truth: the overlay's animation and time into it give the animation's bones at that moment (`posexport` with
  `BONES=1`, X mirrored). The camera is fitted per frame: the boss's heading, the pitch, a scale and an offset (weak
  perspective). The scale gives pixels per metre, so errors are in centimetres on the boss.
- Ranking: the same fit against every 2nd frame of every catalog attack animation of the character (43 for c7100, 40
  for c7110); one frame, no timing.

`probe.py` (pose model), `fit.py bones` (skeletons), `fit.py report` (numbers and two review sheets). Outputs go to
`~/.sekiro-research/pose/`: recording frames and game-derived skeletons, never committed.

## Results (300 frames)

| Measure | Result |
|---|---|
| Fitted joint error (RMS), median | 21 cm (75th percentile 32 cm) |
| Frames under 10 cm / under 20 cm | 20% / 46% |
| Joints within 20 cm: head, shoulders, hips | 59-68% |
| Joints within 20 cm: elbows, knees, ankles | 35-47% |
| Joints within 20 cm: wrists | 28-31% |
| Left and right swapped | 53 of 300 frames |
| True animation first, one frame (c7100 / c7110) | 11% / 14% (chance about 2.5%) |
| True animation in the top 5 | 23% / 31% |

What the error depends on:
- **Not the timing**: allowing ±2 animation frames moves the median from 21 to 19 cm.
- **The boss's size on screen**: far 29 cm, middle 20 cm, near 16 cm.
- **Not the speed** of the arms: slow 22 cm, fast 24 cm.
- **The model's confidence does not pick the good frames**: frames with 10 or more confident joints are no better
  (24 cm). A wrong pose comes with high scores too.

What the review sheets show: on a clear side or front view the detected joints sit on the true skeleton. It fails with
motion blur, a boss filling the frame when the camera is close, lightning and sparks, Wolf in front (the two bodies
mix), and the hakama, cape, bow and sword read as limbs. Many poses at 20-30 cm are roughly right, but one roughly
right frame is not enough to tell the attacks apart.

## Reading

An off-the-shelf human pose model finds Genichiro's torso and head roughly, but not the arms and legs that tell his
attacks apart, and its scores cannot say which frames to trust. That is far from the current references (failure
top-1 about 91%). Untested: whether sequences (about a second of skeletons compared with the animation) recover much of
the gap, and whether a pose model fine-tuned on Sekiro frames would do better; the dev-menu recordings could give it
labels (true 3D pose per frame, camera fitted), but that is a project of its own and still needs recordings per boss.
Non-humanoid bosses (Guardian Ape, the dragon) are out of reach of human pose models either way.
