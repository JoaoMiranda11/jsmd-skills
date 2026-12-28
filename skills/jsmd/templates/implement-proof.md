# implement: a bug no automated test can show

Used by `modes/implement.md` step 4, for a `bugfix` whose failure only shows to someone who looks, listens, or plays.
What follows stands in for the failing test of steps 4 and 7 for that failure alone: the rest stays test-first.

## 1. Look for the test

1. Look for a value behind what is seen that a test in this repo can read, and when there is one, leave this file and
   write the failing test on it: a position, speed, size, color, state, or event the code computes; a layout box, a
   frame, or a snapshot the repo's own tools give; the scene itself with a fixed seed and a stepped clock.
2. These are no reason to go without: the test is hard or slow to write, the area has none yet, the fix is one line,
   the cause is already known. A test that repeats the fix (its constant, its style line), or that checks a model you
   wrote of what the screen does, shows nothing: never write one in its place.
3. With no such value, write `No test: <the values and seams you looked at> · <why none of them shows the failure>`.
   When only a tool the repo lacks could read it, that is the reason: name the tool and install nothing.
4. A `go-on` worker stops here and reports `needs-user` with that line: a `go-on` item still needs a test that fails
   without the change, so a worker never uses the steps below.

## 2. Show the failure before the fix

1. Write down the start state, the steps or scene, and how a broken and a correct run each end, so that someone who
   never saw the bug can tell the two apart. When `investigate` ran, take its reproduction.
2. On the code without the fix, run it twice from a clean start and capture the broken end: an image, a recording, a
   log, numbers. For a bug that comes and goes, count the runs that showed it and the runs in all. Open each capture
   and check it against what you wrote.
3. Write no fix until a run has shown the broken end. When nothing here can run or see the scene, or the broken end
   does not show, say what you tried, ask the user to run it, and wait. One capture from them, or what they saw in
   their own words, is enough.
4. Keep captures outside the repo, in a `mktemp -d` folder, unless the repo has a place for them.

## 3. Show the result after it

1. Run the same scene from the same start with the same settings, twice, and capture the same moment. For a bug that
   comes and goes, make three times the runs it took to show before.
2. When only a person can judge the end (feel, sound) or run the scene, ask the user to in the final report. The
   commit does not wait for it, but until they answer the report says `fix not confirmed`, never that it is done.
3. Now that the cause is known, look once more for a test that fails without the fix. When there is one, write it and
   see it fail: it replaces the `No test` line, and the commit gets no `Not-tested:` trailer.
4. Report the scene with its two ends, and one line each for before and after: the capture's path and how it was
   taken, or who saw it, and what it shows. When step 3 found no test, also report the `No test` line and give the
   commit a `Not-tested:` trailer with the same reason.
