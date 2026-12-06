# ponytail
https://github.com/DietrichGebert/ponytail @ ebd8654 · Licence: MIT; skill frontmatter also MIT.
One always-on prompt that makes a coding agent write the smallest change that fully solves the task, plus review,
audit, and cost-tracking commands built around it.

## Taken
- Before choosing a solution, list everything the change must reach and what it could break for users; that list
  is the scope. `skills/ponytail/SKILL.md:19-21` → `lean` step 2
- An ordered ladder from "skip it" through reuse, standard library, installed dependency, to the least new code.
  `skills/ponytail/SKILL.md:25-32` → `lean` step 3
- No unrequested abstraction or option; bug fixes at the shared cause after a grep of callers; moved code keeps its
  checks; ties go to the edge-case-correct option; non-trivial logic leaves one small test.
  `skills/ponytail/SKILL.md:34-41` → `lean` steps 4–7 and Pitfalls
- A fixed list of what is never cut. `skills/ponytail/SKILL.md:44` → `lean` step 8

## Avoided
- `shortcut:` comments in the code and a command that harvests them: deferred work goes to the tracker or backlog
  through shared rule 11 instead. `skills/ponytail/SKILL.md:42`
- Intensity levels: rigor is already sized by `implement`'s class and `review`'s level, and pushing back on the
  request is `grill`. `skills/ponytail/SKILL.md:46-52`
- Its own closing line on what was skipped: shared rule 9 already asks for it. `skills/ponytail/SKILL.md:15`
- The advertised gains were not taken as given: an independent run of 80 paired tasks measured smaller ones
  (blog.jetbrains.com/ai/2026/07/ponytail-skill-claude-tested).
