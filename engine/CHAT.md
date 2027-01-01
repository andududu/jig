# A chatbot plans a simulated arm's moves

On the engine page choose **Franka Panda**, **Chatbot** and **Put the block in the tray**. Press **Run**. Under the verdict you can read the plan, how long the answer took and the exact question. **Chatbot with camera** also sends and displays an overhead picture.

From the same environment as the engine, use these commands for a fresh conversation.

```sh
python -B -m engine.chat tray
python -B -m engine.chat tray --photo
```

The planner needs macOS, a local Codex command signed in with ChatGPT and, for the picture, Pillow. Each answer uses the subscription. The command runs in a fresh temporary folder with a read-only sandbox, the checkout blocked and shell tools, apps, plugins and hooks disabled. Only HOME and a minimal PATH enter the process. No API key is passed. A missing command, a different login or an answer taking over 20 seconds stops the attempt. There is no substitute plan.

## What happened on the Panda

On 28 December 2026 we tried five fresh starts per job in MuJoCo. Each row used the same shifts in millimetres, −75, −30, +5, +40 and +90, with all other settings at their defaults. Development used +60. We set aside an earlier trial at −85, −45, −10, +35 and +80 after the controller changed. No training. The model was gpt-6-luna at low effort. The times are means per live answer, including command startup and sign-in checks. The simulation pauses during each call.

| Input | Job | Passed | Wrong first plans | Answers | Seconds per answer |
|---|---|---:|---:|---:|---:|
| Positions | Tray | 5/5 | 0/5 | 5 | 3.24 |
| Positions | Stack | 5/5 | 0/5 | 5 | 3.29 |
| Positions | Button | 5/5 | 1/5 | 6 | 2.86 |
| Positions and picture | Tray | 5/5 | 0/5 | 5 | 3.11 |
| Positions and picture | Stack | 3/5 | 2/5 | 9 | 3.26 |
| Positions and picture | Button | 3/5 | 2/5 | 9 | 2.92 |

The button in this table is the one from before 30 December 2026. A real one has replaced it, 25 mm wide, that goes in only 2.25 mm.

**On the real button**, 31 December 2026, positions alone, starts 10 to 19 of the job's usual ones, live answers from the same model:

| Hand | Passed | Same answers, hand control from before |
| --- | ---: | ---: |
| Franka Panda | 10 of 10 | 9 |
| UR5e with Allegro Hand | 10 of 10 | 0 |
| TALOS | 10 of 10 | 0 |

Every run passed with its first plan. All 30 plans were right with the old control too; what failed there was how the hand carried them out: it closed over the cap, came down too fast, or didn't notice that the button was in. The depth is no achievement of the chatbot's: the question says how far to press, and it always answered with that number. The five-finger Tesollo DG-5F can't press this button, with the job's own script or with a right plan: its fingers go down on either side of the cap. The picture was not tried here. An answer took 2.9 seconds on average and about 7,470 tokens, 6,400 of them from the cache.

We counted a first plan as wrong when it had to be replaced. Positions alone passed 15 of 15 jobs. One first plan failed. Adding a picture passed 11 of 15 jobs. Four first plans failed. Across all replies including retries, 13 of 39 plans failed. The average wait was 3.10 seconds per answer.

The chatbot sometimes tried to descend into the button before pressing. With positions alone it corrected this on retry. With the picture it repeated the mistake in two runs. One camera plan finished the stack and then tried another grab. The fingers closed on air, and after two retries the hand was still touching the stack. Another run stopped because the chatbot kept naming the placeholder `object` as a target.

These are small samples with no added sensor error. They do not establish whether a picture helps in general.

## What the chatbot controls

The chatbot gets the job description, physical settings, hand position and measured object positions. The position error set on the page applies only to the objects, the hand position stays exact. The optional image is a separate simulated view. The chatbot selects the sequence, targets and distances. Each move uses the latest measured positions when it starts. The controller handles speeds, fingertip clearance, object dimensions and grip timing. It never asks the job for its step list.

The brain checks for contact and estimates where the parts ended up from its position readings. The engine independently grades each attempt. The chatbot gets up to two more chances from the current scene. Contact is a proxy for a grip, so touching something else can fool it. The real arm was never involved.
