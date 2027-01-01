# Jobs as files, and the check before a run

[Find a job to copy, its settings, units and pass limits](../task-pages/README.md) · [How the task pages are made](../task_pages.py)

A job is a short text file: which arm, which brain, which task, the settings, what counts as done, what must never happen, and what it has to survive. `tray.job` is a good one to read first. Under `done:` the job's usual checks are shown as comments, so the file follows the job if its checks change; a line written there without the `#` replaces them, and lines under `never:` come on top of what the job itself forbids.

    python -m engine.check_job engine/jobs/tray.job

The check reads the file and says, before anything runs, whether the job can work. It answers like a compiler: the line, what is wrong, by how much, and what would fix it.

    engine/jobs/wrong/heavy-slippery.job:12: error: The block weighs 1500 g and its friction is 0.1, so each
    finger must press with 74 N to keep hold of it. The xArm 7's gripper presses with about 18 N on something
    40 mm wide (grip force 32 N; set to 32 N; UFACTORY's gripper manual, p. 34, says 30 N at most): 56 N short.
         12 |   mass: 1500 g   # Block weight
        fix: Any one of these: block friction 0.5 or more; another arm: the UR5e, the Kinova Gen3. With either
        change the check has nothing left against the job.

A fix is a change the check has tried on this very job. At most two are named, the one a person would reach for first (another brain when the aim is off, more grip force when the hold is short). It never offers more knock, camera error or weight off centre than the job has. Where one change leaves nothing open and a nearer one leaves part of the job unchecked, the first is offered. The sentence after the change says what is left: nothing, or what is then still not checked, or that the other points stay.

There are three answers. **Error**: it will fail. **Warning**: too close to call. **Nothing**: nothing stops it. The files in `wrong/` are wrong on purpose, one mistake each. Add `--run` to run each file anyway and see whether the check was right.

## What it checks

- The file itself: names, units, numbers inside what the task takes.
- Whether the thing fits in the gripper, and whether the gripper squeezes hard enough to hold its weight at its friction.
- Button: whether the force needed fits under the force allowed, and whether the arm gives way before the button is in.
- Drawer: whether the fingers find the short handle and how far the drawer stays open after release. The handle reaches 16 mm each side of centre. A finger can still catch the end beyond that, so each arm is tried with the handle moved both ways. The blind script and the brain that looks once aim 12 mm past the goal. Only the brain “Script, live tracking” can make up for the handle spring stretching. While the drawer looks short of the goal and the handle is within 40 mm of the hand, it keeps aiming at least 8 mm ahead. It pulls for up to 1.7 seconds, then waits another 0.3 seconds before letting go or trying again.
- Reach, for every job and arm: the arm's own controller is walked through the job's steps on its joints alone, and the check says how far short the hand stops.
- Everything under `survive:`: the same check, asked again at the low and high of each range and for each seed, so a job that is fine as written but cannot survive what it lists is told so before anything runs. It also says how far each range holds: "At block friction 0.1, nothing stops it up to block weight 324 g; from there to 506 g it is too close to call, and above that it will fail."
- Aim: where each brain will think things are (it never looks, it looked once before a knock, its camera is off) against how far off each arm can be and still do that step.

The rules above cover tray, stack, button, drawer and peg on the Panda, UR5e, xArm 7, Kinova Gen3 and iiwa, with the three step-by-step brains. Any other job or arm can be measured without writing rules for it: `python -m engine.measure_any FOLDER key` tries each setting on its own, about 50 runs per job and arm, and the check then answers from that and says so. Where neither exists it says that only reach was checked.

Each message also has a short form of under ten words ("Won't hold: needs 74 N, has 24 N."), for a page to show first.

    python -m engine.verdict engine/jobs/tray.job --quick

The verdict is the run itself: it takes the job through the variations under `survive:` and says whether it HOLDS, the score, the worst case and the smallest change that breaks it.

### One setting at a time

For the question "which of these numbers matters", a job can ask for each setting changed alone:

    survive:
      one at a time: friction, weight, size by 10 20 30 percent
      shift: -60 to 60 mm
      seeds: 10

- A setting is named by its key (`grip`, `mass`, `size`) or by a word of its label (`friction`, `weight`).
- The percent is of the job's own value for that setting. A step without a sign goes both ways (`10` is -10 and +10); with a sign only that way (`by -30 -10 percent`).
- Every row runs on the same starts: the job's seeds, and the places drawn from the ranges beside the line. The first row is the job as written, the control.
- A step that lands outside what the job takes is not run, and its row says so. A setting that is 0 in the job cannot be varied in percent.

With `one at a time, unknown to the brain: friction, weight, size by 10 20 30 percent` the world gets each step and the brain is not told: it goes on with the job's own value for that setting. That is the question "what if the part is not quite what we measured". It works for the job's own settings (size, weight, friction ...), not for where the thing stands or what the camera does.

`python -m engine.verdict FILE` then prints a table in place of the verdict: setting, step, value, passed of how many, and how that differs from the job as written start by start ("lost 2": two starts that pass as written fail here). `--json` gives the same rows under `table`. At most 600 runs. The page does not make this table yet.

### What the brain believes

A job can say that the brain has other numbers in mind than the world has:

    settings:
      size: 44 mm
    believed:
      size: 40 mm

The world is built from `settings:`; the brain works with the job as it would be with the lines under `believed:` on top. Checks, the place of things and the knock stay with the real job. Only the job's own settings can be believed wrongly. The check before a run judges the job as it truly is and says, as a note, that the belief was not checked: no rule here reads it yet.

### Told or assumed, here or in another simulator

A file can carry a fixed list of runs under `cases:`, one line each, and `python -m engine.cases FILE` runs them. A line names what is different in that run. It can also say what the brain believes in that run, and which simulator runs it:

    settings:
      size: 52 mm
    cases:
      told: seed=3                                            # the brain knows the true width
      assumed: seed=3, believed.size=40 mm                    # the brain takes it for the usual 40 mm
      told in drake: seed=3, simulator=drake                  # the same run in another simulator
      assumed in drake: seed=3, believed.size=40 mm, simulator=drake

So one file replays the same part and the same start once with the usual value assumed and once with the true value told, in one simulator or another. A line's belief goes on top of the file's own `believed:` part; a line that believes the true number (`believed.size=52 mm` here) tells the brain the truth for that one run. The same rules hold as for `believed:`: only the job's own settings, in their units and limits. A simulator the line names has to be able to run the robot and the job, or the line is an error.

## An object from the library

A job can say `object: Stepper, 42 mm` (or by its file's name, `object: stepper_17`) instead of giving a part's numbers. The numbers come from `engine/objects/`, each with where it is from and how far off it may be, and the check also tries the unlucky end of that range. An object is a thing: where its shape, depth and height are known the job takes those too (the stepper motor is a box of 42.3 x 42.3 x 48 mm, the coffee can a cylinder), and the run carries its name. An object that is bigger than a job takes is not run smaller than it is: the sugar box is 175 mm tall and the pushing job takes parts up to 160 mm, so the check says it does not fit yet (`jobs/wrong/sugar-box.job`). The tray and the stack take parts up to 220 mm tall. One of the ten (square plate) has only a width, a weight and a friction so far. `python -m engine.objects` lists the library. None of its numbers was measured by us: they are published figures, makers' sheets, material tables and guesses, and each is marked as such.

## Your own object

A part that is not in the library is given in the file itself, as lines under its name:

    object: Bracket B12
      shape: box
      size: 38 mm, 36 to 40, measured, calipers on the bench, 29 Dec
      depth: 60 mm, measured, calipers on the bench, 29 Dec
      height: 25 mm, 24 to 26, published, maker's drawing 4711
      mass: 210 g, 205 to 215, measured, kitchen scale
      grip: 0.5, 0.3 to 0.8, guessed

Each line is one number: the value, then its low and high end if there is one, then where it is from in one of three words (measured, published, guessed), then the source. `shape` is box or cylinder; a cylinder has no depth. `size` is the width or the diameter, `mass` the weight in grams, `grip` the friction against the fingertip.

The low and the high end may be left out: one reading has no range, and the job is then run at that one value. Where they stand, the job has to survive them, like a library object's. Refused, with the line named: a low end above the value or a high end below it; a number without one of the three words; a measured or published number that does not say where it is from. A guess may stand alone. "Measured" here is the word of whoever wrote the file, and the check says so; nothing in such a file was measured by us.

A name the library has is refused with other numbers under it, and a name that is neither in the library nor followed by numbers is an error: it is never run as some block with that name.

On the page, "Your own object" saves such a thing, and it then stands in the list for every task with a part. A saved thing is never changed (runs that name it keep meaning the same numbers); a changed one needs a new name. It can be deleted and brought back. A job file opened or run on the page leaves its object in that list.

## Ranges

What is listed under `survive:` is also what many runs are drawn from. On the page, "Run 20 variations" takes the ranges of the open job file: first the corner the check likes least, then the other corners, then draws spread evenly over every range, each range cut into as many slices as there are draws. The same file gives the same runs. `python -m engine.ranges FILE` prints them without running anything. Only what is listed varies; everything else stays as written.

A camera out of place can have a range too, for a brain that looks through that camera: `misplaced top right: 0 to 20 mm` under `survive:` (right, up or back in the camera's own picture; `misplaced.top.right` in a request). A brain that does not look through it is refused with the line, because moving that camera changes nothing. The batch on the page runs it; `python -m engine.verdict` leaves it out for now and says so.

The result counts the two kinds apart. The corners were picked to be hard, so they say where the job breaks and nothing about how often it passes. Only the evenly spread runs describe the range as a whole, and only they get a likely share ("16 of 16, likely 80 to 100 percent").

A job file has everything its run needs: the simulator, the seed, and for a brain that asks for something (your own brain asks for its address) a line for each answer under `brain:`. Written, read back and run again, it is the same run row for row.
