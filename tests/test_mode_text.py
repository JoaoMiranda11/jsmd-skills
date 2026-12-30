"""Checks rules that live in the text of mode files and templates, where one file points at another."""
import json
import re
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "jsmd"
TEAM_MD = "mods/roles/templates/team.md"
MODE_FILES = sorted(SKILL.glob("modes/*.md"))
POINTER = re.compile(r"`templates/([a-z0-9-]+\.md)`\s*§\s*")


def _template_pointers(content):
    """Yield `(template_name, rest)` for every pointer without consuming following lines or pointers."""
    for match in POINTER.finditer(content):
        tail = content[match.end():].splitlines()[:2]
        yield match.group(1), " ".join(" ".join(tail).split())


def _check_template_pointers(label, content):
    for name, rest in _template_pointers(content):
        template = SKILL / "templates" / name
        assert template.is_file(), f"{label} names templates/{name}, which does not exist"
        headings = re.findall(r"^## (.+)$", template.read_text(encoding="utf-8"), re.MULTILINE)
        assert any(re.match(re.escape(h) + r"(?!\w)", rest) for h in headings), f"{label}: no section of {name} starts '{rest[:30]}'"


def test_a_pointer_to_a_heading_that_only_starts_like_one_is_refused():
    with pytest.raises(AssertionError, match="no section of review-levels.md starts 'Levels"):
        _check_template_pointers("sample.md", "See `templates/review-levels.md` § Levels.")
    _check_template_pointers("sample.md", "See `templates/review-levels.md` § Level, then stop.")


def text(rel):
    """The file's text with every run of whitespace made one space, so a wrapped phrase still matches."""
    return " ".join((SKILL / rel).read_text(encoding="utf-8").split())


def raw(rel):
    return (SKILL / rel).read_text(encoding="utf-8")


POINTING = [SKILL / "SKILL.md", *MODE_FILES, *sorted(SKILL.glob("templates/*.md"))]


@pytest.mark.parametrize("path", POINTING, ids=lambda p: str(p.relative_to(SKILL)))
def test_every_template_section_a_mode_names_exists(path):
    _check_template_pointers(path.name, path.read_text(encoding="utf-8"))


def test_template_pointer_check_catches_consecutive_and_same_line_pointers():
    review = raw("modes/review.md")
    stale = review.replace("`templates/review-depth.md` § Boundary questions",
                           "`templates/review-levels.md` § Boundary questions")
    assert stale != review
    with pytest.raises(AssertionError, match="no section of review-levels.md starts 'Boundary questions"):
        _check_template_pointers("review.md", stale)
    same_line = "See `templates/review-levels.md` § Axes and `templates/review-levels.md` § Missing."
    with pytest.raises(AssertionError, match="no section of review-levels.md starts 'Missing"):
        _check_template_pointers("sample.md", same_line)


def test_review_level_table_lives_in_its_template():
    assert "| 3 Standard |" in raw("templates/review-depth.md")
    assert "| Level | Adds |" not in raw("modes/review.md")
    review = text("modes/review.md")
    assert "Show the table of `templates/review-depth.md`" in review
    assert "rule under the level table" not in review and "when the rule under `## 1` step 4 calls" in review
    assert "The security-review step runs at levels 4 and 5" in review


def test_review_takes_a_level_its_calling_step_names_and_goes_on_to_the_commit():
    one = text("modes/review.md").split("## 1. Pick the level")[1].split("1. Read the changed file list")[0]
    assert ("A level the user gave (`/jsmd review 4`) or the calling step names (`implement` step 7) is the pick: "
            "go on to `## 2` in this reply") in one
    assert "still rating Criticality on the changed lines (step 2), for the security-review rule." in one
    assert ("- Run `review` on the diff, then commit, at the level `templates/review-levels.md` § Level gives for "
            "the class as built and the size of the diff as built.") in text("modes/implement.md")
    assert "Run `review` on the fix diff at the level `implement` step 7 gives, then commit" in text(
        "templates/implement-revise.md")


def test_comms_heredoc_format_lives_in_the_card_and_the_guard_rules_stay():
    card = raw("templates/card.md")
    assert "## Noting an approved call" in card and card.count("JSMD_APPROVED_ARGS") == 2
    comms = text("modes/comms.md")
    assert "JSMD_APPROVED_ARGS" not in comms
    assert "`templates/card.md` § Noting an approved call" in comms
    for rule in ("only for text step 9 approved", "never to get past the guard", "Blocked twice counts only after",
                 "On `refused`, fix what it names and rerun"):
        assert rule in comms, rule


def test_implement_default_branch_and_worktree_base_live_in_a_template():
    implement = raw("modes/implement.md")
    assert "symbolic-ref" not in implement and "--is-ancestor" not in implement
    template = text("templates/default-branch.md")
    assert "git symbolic-ref --short refs/remotes/<remote>/HEAD" in template
    worktree = text("templates/implement-cases.md").split("## Worktree base")[1]
    assert "git merge --ff-only --no-overwrite-ignore <base-sha>" in worktree
    assert "for a `go-on` worker it is the `base` its brief names, never the default branch" in worktree


def test_skill_files_list_names_the_new_templates():
    assert "`templates/artifacts.md` § Templates lists them" in text("SKILL.md").split("## Files")[1]
    files = text("templates/artifacts.md").split("## Templates")[1]
    assert "review levels" in files and "default branch)" in files and "implement revise," in files
    assert "round summary" in files
    assert "go-on level check" in files
    assert "number check," in files
    assert "run report and its audit" in files
    assert "voice samples" in files
    for name in ("router cases", "shared rules", "implement ticket", "implement cases", "review depth"):
        assert name in files and (SKILL / "templates" / f"{name.replace(' ', '-')}.md").is_file(), name


def test_number_check_template_asks_the_claim_first_and_ends_in_one_verdict():
    body = raw("templates/number-check.md")
    headings = re.findall(r"^## (.+)$", body, re.MULTILINE)
    assert headings[:3] == ["Claim", "From runs", "Verdict"]
    for verdict in ("faster", "slower", "no measurable difference", "inconclusive"):
        assert f"`{verdict}`" in body, verdict
    flat = text("templates/number-check.md")
    for phrase in ("paired difference", "resolution", "range of the paired differences",
                   "At least 5 runs of each side, alternated A B A B ..., giving at least 5 pairs",
                   "the changed side minus the other side", "which direction is better",
                   "Take the first rule that applies", "Otherwise, `inconclusive`",
                   "overlapping ranges do not decide the verdict", "ranges overlap",
                   "the same window does not replace alternation"):
        assert phrase in flat, phrase
    assert body.index("Take the first rule that applies") > body.index("## Verdict")
    assert re.search(r"ranges overlap.*verdict: `faster`", flat)


def test_pr_watch_and_review_cost_point_at_number_check():
    for mode in ("pr", "watch"):
        assert "`templates/number-check.md`" in raw(f"modes/{mode}.md"), mode
    cost = [l for l in raw("templates/review-levels.md").splitlines() if l.strip().startswith("| Cost |")]
    assert len(cost) == 1
    question, high = cost[0].split("|")[2:4]
    assert "`templates/number-check.md`" in question and "number-check" not in high
    assert "§ Axes" in text("modes/review.md")
    watch = text("modes/watch.md")
    for phrase in ("read each source once now", "green: carry on to the next planned round",
                   "yellow: name the source that is not green", "red: read `modes/comms.md`",
                   "No number, no colour", "is not comparable"):
        assert phrase in watch, phrase
    assert "five alternated pairs" in watch


@pytest.mark.parametrize("mode", ["validate", "support", "minutes"])
def test_wait_back_and_done_go_through_the_todo_verbs(mode):
    body = text(f"modes/{mode}.md")
    assert not re.search(r"todo\.py (wait|back|done)", body)
    assert re.search(r"the `todo` mode's `(wait|back|done) <[^`]*>` verb", body)


def test_support_still_starts_the_item_with_todo_py():
    assert "`scripts/todo.py start <id>`" in text("modes/support.md")


def test_settings_writes_go_through_config_set():
    for path in MODE_FILES:
        assert not re.search(r"(in|into) the settings file", text(f"modes/{path.name}")), path.name
    assert "`scripts/config.py set routine '<json>'`" in text("modes/routine.md")
    assert "`scripts/config.py set reply.focus true`" in text("modes/focus.md")
    assert "`scripts/config.py set reply.lean true`" in text("modes/lean.md")
    comms = text("modes/comms.md")
    assert "`scripts/config.py set voice '<json>'`" in comms
    assert "`config.py get comms.places`" in comms and "`config.py set comms.places '<json>'`" in comms


REPO = SKILL.parents[1]


def test_routine_start_only_tags_you_or_agent_and_dispatches_nothing():
    routine = text("modes/routine.md")
    assert "dispatch" not in routine
    assert "Tag each Now item `you`" in routine and "or `agent` (has a clear finish line" in routine
    assert "that mode's dispatch offer" not in text("mods/roles/modes/orchestrate.md")
    assert "in place of that mode's step 4 tags, one table" in text("mods/roles/modes/orchestrate.md")
    row = next(line for line in (REPO / "README.md").read_text(encoding="utf-8").splitlines()
               if line.startswith("| `dispatch` |"))
    assert "routine start" not in row and "lead start" in row
    assert "asks before dispatching" not in (REPO / "evals" / "routing.jsonl").read_text(encoding="utf-8")
    assert "routine (dispatch" not in (REPO / "refs" / "REFS.md").read_text(encoding="utf-8")


def test_the_week_plan_lives_in_routine_after_the_day_sources():
    routine = raw("modes/routine.md")
    assert re.search(r"^## week$", routine, re.MULTILINE)
    assert routine.index("Propose **Now**") < routine.index("run `## week`") < routine.index("4. Tag each Now item")
    assert routine.index("Blocking section") < routine.index("run `## week`")
    assert "return to the step that called it" in routine and "go on with `start` step 4" not in routine
    assert "`weeks/YYYY-Www.md`" in text("modes/routine.md").split("## start")[0]  # Setup names the file
    end = text("modes/routine.md").split("## end")[1]
    assert "When a `weeks/` file covers <date>, add the day's line to its Progress" in end
    lead = text("modes/lead.md")
    assert "plan the week" not in lead and "week file" not in lead and "weeks/" not in lead.split("## start")[0]
    assert "The week plan, when due, came from `modes/routine.md` `start` step 3 (`## week`): plan nothing here." in lead
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert not [line for line in readme.splitlines() if "lead start" in line and "week" in line]
    assert [line for line in readme.splitlines() if line.startswith("/jsmd routine start") and "week" in line]
    assert "(`start` also plans the week when due)" in text("SKILL.md")


def test_routine_start_shows_blocking_actions_apart_from_now():
    routine = text("modes/routine.md")
    step3 = routine[routine.index("3. Propose **Now**"):routine.index("4. Tag each Now item")]
    assert "`scripts/config.py backlog --cwd <repo>`" in step3 and "`routine.repos`" in step3
    assert "Blocking section" in step3 and "outside `todo.py limits` and outside Now" in step3
    assert "never write them to the day file" in step3 and "`unavailable: <reason>`, never as empty" in step3
    assert "Blocking" not in raw("templates/day.md")


def test_lead_end_settles_sessions_before_routine_end_records_them():
    lead = text("modes/lead.md")
    end = lead[lead.index("## end"):lead.index("## Stop when")]
    assert end.index("`lead.close`") < end.index("`modes/routine.md` `end`") < end.index("Delete the check-in")
    assert "one `Sessions:` line per session" in end
    assert re.search(r"^Sessions: ", raw("templates/day.md"), re.MULTILINE)
    routine_end = text("modes/routine.md").split("## end")[1]
    assert "when `lead end` runs it, one `Sessions:` line per session" in routine_end


def test_lead_briefs_and_handoffs_take_the_worktree_slug():
    lead = text("modes/lead.md")
    assert "briefs/<id>" not in lead and "handoffs/<id>" not in lead
    assert lead.count("<worktree>.md") >= 3
    assert "`<worktree>` is the session's `{worktree}` value" in lead


def test_implement_accepts_a_ticket_or_plan_file_and_waits_once():
    implement = raw("modes/implement.md")
    step1 = text_of(implement, "1. Classify", "2. Say")
    step2 = text_of(implement, "2. Say", "3. Check")
    step3_mode = text_of(implement, "3. Check", "4. Let the type")
    assert "`templates/implement-reference.md` § Class requirements" in step3_mode
    step3 = step3_mode + " " + text("templates/implement-reference.md").split("## Run it")[0]
    assert "and wait" not in step1 and "Show them with step 2's recommendation." in step1
    assert "Show class, type, axes, and this recommendation in one message." in step2
    assert "never lower it below what a high axis requires" in step2
    assert ("Wait once when the class is `critical`, the type is a spike, `dispatch` names another model than this "
            "session's, step 3 requires something that is missing, or the request leaves open a choice that changes "
            "what is built") in step2
    assert "a tracker item, a plan file, or a request that states a result a check can show" in step3
    assert "Otherwise go on in the same reply without waiting: the user can still stop it or raise the class." in step2
    assert "a ticket file in the repo as `tickets` writes it, a tracker item, a plan file, or a request" in step3
    assert "for a ticket file, a plan file next to it" in step3
    assert "`<ticket-stem>.plan.md` in the ticket's folder" in step3
    assert "the review level comes from `templates/review-levels.md` § Level" in step3 and "| Review |" not in step3
    last = " ".join(implement.rstrip().split("\n\n")[-1].split())
    assert last.startswith("Next: `pr`") and "`watch`" in last and "`critical`" in last
    assert re.search(r"`spike`[^;]*\bnone\b|\bnone for a `spike`", last), last
    rules = (REPO / "evals" / "rules.jsonl").read_text(encoding="utf-8")
    assert "names brief and grill as missing" not in rules and "accepts the ticket 07 file in place of a brief" in rules


def text_of(body, start, end):
    return " ".join(body[body.index(start):body.index(end)].split())


def test_implement_makes_no_second_worktree_inside_a_linked_one():
    step6 = text_of(raw("modes/implement.md"), "6. Before committing", "7. For a single ticket")
    assert "`git rev-parse --path-format=absolute --git-dir`" in step6
    assert "`git rev-parse --path-format=absolute --git-common-dir`" in step6
    assert ("(a linked worktree), or this run makes a worktree, follow `templates/implement-cases.md` § Worktree before "
            "you make one or edit in it") in step6
    worktree = text("templates/implement-cases.md").split("## Worktree ")[1]
    assert "create no worktree, even with `worktree_use: always`" in worktree
    assert "except inside a `go-on` worker, which keeps its branch" in worktree


def test_investigate_proposes_a_mitigation_before_the_hunt():
    body = raw("modes/investigate.md")
    assert body.index("2. If users are affected, propose a mitigation that needs no deploy") < body.index("List hypotheses")
    numbers = [int(n) for n in re.findall(r"^(\d+)\. ", body.split("## Steps")[1].split("## Stop when")[0], re.MULTILINE)]
    assert numbers == list(range(1, len(numbers) + 1))


def test_review_asks_a_scenario_only_of_defects_from_level_3():
    review = text("modes/review.md")
    assert "Keep a candidate only if" not in review
    step5 = review[review.index("5. From level 3"):review.index("6. Run security-review")]
    assert "keep a defect only with its failure scenario" in step5 and "At levels 1 and 2" in step5
    assert "A Standards or Spec finding is kept at any level with the rule or criterion it breaks" in step5
    assert "scenario (level 3+ defect), what goes wrong (level 1-2 defect), or the rule or criterion broken" in text(
        "templates/review-report.md")  # moved from review.md `## 2` step 9 to the template's § Findings
    assert "as `templates/review-report.md` § Findings says" in review
    assert "with what `## 2` step 5 asks for its kind" in review
    assert "every finding has a location and what `## 2` step 5 asks for its kind" in review
    assert "and a scenario." not in review
    levels = raw("templates/review-depth.md")
    assert "Read at the pinned sha with callers" not in levels
    assert "| 3 Standard | Read callers and tests; boundary questions; a failure scenario per defect |" in levels
    panel = text("templates/review-panel.md")
    assert "Without one, drop it" not in panel
    assert "A Standards or Spec finding needs the rule or criterion it breaks. Without either, drop it." in panel
    assert "<state or input → action → wrong result; or the rule or criterion broken>" in panel
    assert "<file:line> · <claim> · <scenario, or rule broken>" in panel


def test_review_checks_out_someone_elses_pr_at_the_pinned_sha():
    body = raw("modes/review.md")
    step1 = text_of(body, "1. Pin the target", "2. Collect what the chosen level needs")
    assert "`git worktree add --detach <path> <sha>`" in step1 and "`mktemp -d`" in step1
    assert "`git -C <path> rev-parse HEAD` equals the sha" in step1 and "Remove the worktree after" in step1
    assert body.rstrip().splitlines()[-1] == "Next: `pr` when the PR is yours; otherwise none."


def test_backlog_says_where_a_routine_source_is_found():
    """`pick` and `review` said that no source reached the tracker, with one in the settings, and never looked."""
    verbs = text_of(raw("modes/backlog.md"), "## Verbs", "## Show")
    assert "the entry of `scripts/config.py get routine.sources` that matches the id: look there before" in verbs


def test_backlog_move_reports_dependents_of_a_demoted_item():
    move = text_of(raw("modes/backlog.md"), "## move", "## pick")
    assert "Release its old id as" not in move
    assert "Remove its old id from every `blocked` and `unblocks`" in move
    assert "\"blocker demoted to <I-id>, decide\", never as ready" in move
    assert "write the `I-` id in its place, so that `pick` skips the item" in move  # or the files showed it as open
    assert "An action left with no `unblocks` moves to Other" in move
    refine = text_of(raw("modes/backlog.md"), "## refine", "## move")
    assert "write the new `T-` id where a `blocked` names the idea" in refine
    assert "writing the ids of the lines that replace it where a `blocked` names it" in refine  # split into tickets
    assert "A dropped idea leaves every `blocked` too" in text_of(raw("modes/backlog.md"), "## review", "## Stop")


def test_focus_keeps_full_tables_and_estimates_only_timed_work():
    focus = text("modes/focus.md")
    assert "Give concrete time estimates" not in focus
    assert "When the reply proposes work that takes time, estimate that work in minutes" in focus
    assert "never commit the user to a date." in focus
    assert "the review findings list" in focus and "prints it whole" in focus
    assert "\"Soon\" and \"a bit\" are not estimates: when step 6 calls for one, give minutes." in focus


CUT = {
    "guide": ["Record source ref and short sha per repository.", "Use the production ref, not the working tree, for code claims.",
              "In examples use synthetic data only.", "Reference env vars by name only, never values.",
              "Cite every technical claim with path:line@sha.", "Mark deductions made without reading as `(inferred)`.",
              "Mark claims the repository cannot prove as `(to confirm: who)`.",
              "Do not build the module map from documentation; use the tree.", "Do not copy real data into examples."],
    "drift": ["Code beats docs (shared rule 2)"],
    "handoff": ["Decisions as pointers (spec, ADR, ticket, commit, URL), never copied."],
    "config": ["Secrets never go in the settings: store the name of an env var, not its value."],
    "implement": ["Tests that pass from cache: force a rerun."],
    "quiet": ["Let the wrapper keep failures, errors, warnings, and the summary line.",
              "The wrapper is never worse than raw output", "Do not derive file positions from compacted output.",
              "Do not report a green summary as exit code 0"],
    "explain": ["Do not turn \"shorter\" into telegram-style fragments.",
                "Do not replace a known glossary term with a new coinage."],
}


@pytest.mark.parametrize("mode", sorted(CUT))
def test_lines_that_repeat_a_shared_rule_or_an_earlier_step_are_gone(mode):
    body = text(f"modes/{mode}.md")
    for line in CUT[mode]:
        assert line not in body, line
    numbers = [int(n) for n in re.findall(r"^(\d+)\. ", raw(f"modes/{mode}.md"), re.MULTILINE)]
    if mode in ("guide", "quiet"):
        assert numbers == list(range(1, len(numbers) + 1))


def test_kept_lines_of_the_cut_modes_stay():
    assert "Redact secrets and personal data." in text("modes/handoff.md")
    assert "Report the exit code the wrapper returns" in text("modes/quiet.md")
    assert "Do not answer a question the user did not ask." in text("modes/explain.md")
    assert "## Pitfalls" not in raw("modes/quiet.md")


def test_comms_names_the_fields_the_scripts_print():
    comms = text("modes/comms.md")
    assert "On `null`" not in comms and "only on `true`" not in comms
    assert "Run `comms.py circle <place>`. When its `circle` field is null" in comms
    assert "run `comms.py sample` and review only when its `review` field is true" in comms


def test_comms_requires_the_review_of_an_ask_or_a_negative_claim_beyond_the_team():
    step8 = " ".join(text_of(raw("modes/comms.md"), "8. Independent review", "9. Show the user").split())
    required = step8[:step8.index("otherwise run `comms.py sample`")]
    assert ("both hold: the circle is `org`, and the card has an `Ask` or the draft makes a negative claim "
            "(something does not exist, is not recorded, or is not sent)") in required


def test_comms_step_4_takes_a_one_off_circle_and_says_the_guard_refuses_it():
    comms = text("modes/comms.md")
    step4 = comms[comms.index("4. Run `comms.py check"):comms.index("5. Select what")]
    assert "none for a message with no facts" in step4 and "add `--dest-circle <circle>`" in step4
    assert "the send guard and `comms.py approved` still refuse it" in step4


def test_security_review_alone_has_a_rule():
    assert "run alone, a defect gives its failure scenario" in text("modes/review.md")


SPEC_ORDER = ["Problem", "Decisions", "Open questions", "Risks", "Contract", "Seams", "Out of scope", "Rollout"]


def test_spec_puts_open_questions_after_decisions_and_risks_only_when_concrete():
    template = raw("templates/spec.md")
    assert re.findall(r"^## (.+)$", template, re.MULTILINE) == SPEC_ORDER
    risks = text("templates/spec.md").split("## Risks")[1].split("## Contract")[0]
    assert "unless a concrete risk changes the contract, a test, or the rollout" in risks
    assert "its consequence; where to check it" in risks
    assert "link to source" in template and "delete this whole section if no service or front/back boundary" in template
    step6 = text_of(raw("modes/spec.md"), "6. Use these sections", "7. Before finishing")
    found = [name for name in SPEC_ORDER if f"- {name}" in step6]
    assert found == SPEC_ORDER and sorted(found, key=step6.index) == SPEC_ORDER
    assert "Decisions, each with a link to its source" in step6 and "Contract, if any" in step6
    assert "only when a concrete risk changes the contract, a test, or the rollout" in step6
    assert "its consequence and where to check it; otherwise drop the section" in step6


def test_spec_gives_every_relevant_edge_a_destination():
    step7 = text_of(raw("modes/spec.md"), "7. Before finishing", "8. Keep the spec")
    assert "Give every relevant edge you found a destination" in step7
    assert "a recorded decision, an Open questions line, or an Out of scope line" in step7
    assert "never drop one silently" in step7


def test_tickets_fill_touches_and_find_shared_files_by_its_intersection():
    tickets = raw("modes/tickets.md")
    step4 = text_of(tickets, "4. Draft numbered tickets", "5. Write acceptance criteria")
    assert "Fill `## Touches`" in step4 and "a symbol id only when the path is ambiguous or shared" in step4
    assert "the router's rule for replaced templates" in step4
    step7 = text_of(tickets, "7. Add blocking edges", "8. Order the list")
    assert "Use `Blocked by` lists for tickets that must merge first." in step7
    assert "the intersection of the two tickets' `Touches` paths" in step7
    assert "without `Touches`, say so and take its files from its text" in step7


def test_tickets_criteria_name_what_decides_them_and_fail_for_their_reason():
    tickets = raw("modes/tickets.md")
    step5 = text_of(tickets, "5. Write acceptance criteria", "6. Verify each criterion")
    assert "Name the observation or result that decides each criterion." in step5
    step6 = text_of(tickets, "6. Verify each criterion", "7. Add blocking edges")
    assert "Each criterion must fail there for the reason it states" in step6
    assert "a symbol this ticket creates" in step6 and "a missing fixture, or a broken setup is not red" in step6
    assert "propose a setup ticket first or name the blocker; edit nothing before approval" in step6


def test_implement_reads_the_touched_files_before_rating_and_again_after_a_blocker():
    implement = raw("modes/implement.md")
    step1 = text_of(implement, "1. Classify", "2. Say")
    assert step1.index("read the files the change touches") < step1.index("Rate the five axes")
    assert "from the ticket's `Touches` when it has one" in step1
    assert "After a blocker merges, read them again and re-check `Touches` against what it changed" in step1
    assert "before rating Criticality" not in implement.split("## Pitfalls")[1]


def test_implement_step_5_points_to_the_ticket_and_adds_no_wait():
    implement = raw("modes/implement.md")
    step5 = implement[implement.index("5. Restate"):implement.index("6. Before committing")]
    assert len(step5.strip().splitlines()) <= 3 and "wait" not in step5 and "ask" not in step5
    step5 = " ".join(step5.split())
    assert "point to the ticket, `brief`, or plan by path, or say it is in the conversation." in step5
    assert "If the input plan lives only in the conversation" not in implement


def test_implement_compares_its_work_with_touches_before_review():
    implement = raw("modes/implement.md")
    step7_mode = text_of(implement, "7. For a single ticket", "8. Write the commit")
    assert "`templates/implement-ticket.md` § Touches comparison" in step7_mode
    step7 = step7_mode + " " + text("templates/implement-ticket.md").split("## Touches comparison")[1]
    assert step7.index("compare your work with the ticket's `Touches`") < step7.index("Run `review`")
    assert "`git diff --name-status -M <from>` and `git status --porcelain`" in step7
    assert "(a `D` with a `??` of the same file is a move)" in step7 and "add -A -N" not in step7
    assert "step 6's `<base-sha>`, else `git merge-base HEAD <base>`" in step7
    assert "one line per file touched but not listed and per file listed but not touched" in step7
    assert "never waiting on it" in step7
    assert "besides the line per unrelated finding (shared rule 11)" in " ".join(step7.split())
    step4 = text_of(implement, "4. Let the type", "5. Restate")
    assert "`spike`: follow `templates/implement-cases.md` § Spike." in step4
    spike = text("templates/implement-cases.md").split("## Spike")[1].split("## ")[0]
    assert "No production code and no PR." in spike and "Its empty diff is no `Touches` deviation." in spike


def test_implement_push_checks_live_in_the_default_branch_template():
    step6 = text_of(raw("modes/implement.md"), "6. Before committing", "7. For a single ticket")
    assert "`templates/default-branch.md` § Pushing" in step6 and "ls-remote" not in step6
    pushing = text("templates/default-branch.md").split("## Pushing")[1]
    assert "`git ls-remote --exit-code --heads <remote> refs/heads/<branch>` (exit 0: it exists, ask; exit 2" in pushing
    assert "stop, and never open a PR for it" in pushing
    assert "After another rejection, such as a hook's, open the PR only once the fixed push succeeds." in pushing


def test_implement_folds_the_worker_report_and_skipped_test_rules():
    implement = text("modes/implement.md")
    assert "9. A worker reports done with the test command and its output, never with a marker string." in implement
    assert "10. If a test is skipped inside a worktree (missing gitignored file, missing env var), treat it as not run." in implement


def test_implement_runs_typecheck_and_lint_apart_from_the_suite_once_at_the_end():
    step7 = text_of(raw("modes/implement.md"), "7. For a single ticket", "8. Write the commit")
    assert "Run typecheck and lint; once at the end, run the full relevant suite." in step7

def test_todo_template_puts_the_next_id_marker_first():  # todo.py add --name writes a missing one: test_todo.py
    assert "is the first line of the file, above any title" in text("templates/todo.md")


def test_todo_review_warns_that_a_moved_item_keeps_its_old_date():
    review = text("modes/todo.md")
    step3 = review[review.index("3. Run `todo.py later`"):review.index("4. Change nothing")]
    assert "`move` records no event, so an item moved into Later is dated by its last event" in step3


def test_implement_branch_fallbacks_live_in_the_default_branch_template():
    step6 = text_of(raw("modes/implement.md"), "6. Before committing", "7. For a single ticket")
    assert "`templates/default-branch.md` § Without settings" in step6
    assert "`templates/implement-cases.md` § Worktree" in step6
    assert "name it like the repo's recent branches" not in step6
    fallback = text("templates/default-branch.md").split("## Without settings")[1].split("## ")[0]
    assert ("`branch: null` (no pattern set): name it like the repo's recent branches, then run "
            "`scripts/config.py branch --name <name>` for its worktree path; start from the printed `base`.") in fallback
    assert ("Without `git` settings, or when `base` prints `null`, follow the repo's recent branches and start from "
            "the local default branch as § Default branch resolves it.") in fallback
    cases = text("templates/implement-cases.md")
    assert "Before the first edit in a worktree made for this run, follow § Worktree base." in cases
    base = cases.split("## Worktree base")[1]
    assert "for a `go-on` worker it is the `base` its brief names" in base


IMPLEMENT_GRAPH_REDIRECT = ("Asked to run a ticket graph: say in one line that `/jsmd go-on start` on the tickets "
                            "folder runs it; stop.")

GO_ON_PREAMBLE = """Inside a `go-on` worker, the brief sets the class, model, effort, worktree, branch, and base; it is the `brief` step 3
asks, and the run's start met the rest of step 3. Skip the waits of steps 1 to 3 and the branch naming of step 6,
claim nothing in step 7, and write nothing to a tracker or backlog: put what only the user can do in the report.
Run `review` alone, with no second agent and no install: the run's own check and reviewer cover the rest. Report
`needs-user` instead of building when you rate the change above the brief's class. With no ticket, the report's `done`
says the `Touches` comparison was skipped (step 7).
"""


WORKER_POINTER = "Inside a `go-on` worker, read `templates/implement-ticket.md` § Worker first."


def test_implement_revise_is_its_own_section_that_a_go_on_worker_never_runs():
    implement = raw("modes/implement.md")
    assert not (SKILL / "modes" / "revise.md").exists()
    revise = text_of(implement, "## revise", "## Stop when")
    assert revise.startswith("## revise `implement revise <PR>`: follow `templates/implement-revise.md`;")
    assert "`## Steps` still holds wherever it does not say otherwise" in revise
    assert "For `implement graph`:" not in implement and "integration branch" not in implement
    assert implement.index(IMPLEMENT_GRAPH_REDIRECT) < implement.index(WORKER_POINTER) < implement.index("1. Classify")
    assert re.findall(r"^(\d+)\. ", implement.split("## Steps")[1].split("## Stop when")[0], re.MULTILINE) == [
        str(n) for n in range(1, 11)]
    assert "follow `templates/implement-revise.md`" in revise
    assert "Never inside a `go-on` worker: report `needs-user` instead." in revise
    assert GO_ON_PREAMBLE in raw("templates/implement-ticket.md").split("## Worker")[1].split("## Claim")[0]
    stop = text_of(implement, "## Stop when", "## Pitfalls")
    assert ("For `revise`: every listed item has a verdict, each fix is verified or reported not fixed with its "
            "output, replies are drafted, and the push is done, declined, or not needed.") in stop
    assert "revise" not in raw("modes/go-on.md") and "revise" not in raw("templates/go-on-brief.md")


def test_a_ticket_graph_routes_to_go_on():
    tickets = " ".join(raw("modes/tickets.md").rstrip().split("\n\n")[-1].split())
    assert tickets.startswith("Next: `implement` for one ticket; `go-on start` on the tickets folder "
                              "(`go_on.py plan --tickets <dir>`) for the graph;")
    router = (SKILL / "SKILL.md").read_text(encoding="utf-8").splitlines()
    assert "ticket graph" not in next(line for line in router if line.startswith("| `implement` |"))
    assert "`go_on.py plan --tickets`" in next(line for line in router if line.startswith("| `go-on` |"))


REVISE_SECTIONS = ["Scope", "Resolve the PR", "Spec", "Class", "Collect", "Triage", "Fix", "Verify", "Drafts", "Push"]
WRITE = re.compile(r"gh (pr (review|comment|edit|merge|ready)|api[^`]*(-X|--method|-f |-F |--field|--raw-field|--input))"
                   r"|git push")


def test_implement_revise_template_triages_drafts_and_writes_only_after_the_push_plan():
    body = raw("templates/implement-revise.md")
    assert body.startswith("# Implement revise\n")
    assert re.findall(r"^## (.+)$", body, re.MULTILINE) == REVISE_SECTIONS
    assert not re.search(r"\.md:[0-9]", body) and "old step" not in body
    assert "gh api" not in body
    push = body.index("## Push")
    assert all(m.start() > push for m in WRITE.finditer(body)) and WRITE.search(body[push:])
    section = {name: " ".join(part.split()) for name, part in
               zip(REVISE_SECTIONS, re.split(r"^## .+$", body, flags=re.MULTILINE)[1:])}
    scope = section["Scope"]
    assert "`go-on` worker" in scope and "`state=needs-user`" in scope and "GitHub only" in scope
    assert "every `gh` read in this template" in scope and "pasted" in scope
    pr = section["Resolve the PR"]
    assert "headRefOid" in pr and "`git rev-parse <pinned sha>`" in pr and "`git rev-parse HEAD`" in pr
    assert "Create no branch and no PR" in pr
    assert "use the PR body and say so" in section["Spec"]
    cls = section["Class"]
    assert "from this conversation, then from the PR body" in cls and "wait once" in cls
    assert "Steps 2 and 3 of `implement` do not run again" in cls
    collect = section["Collect"]
    assert "`templates/review-report.md` § Threads step 1" in collect
    for phrase in ("neither resolved nor outdated", "every non-empty review body", "not written by the PR author",
                   "Bots are included", "listed total", "unknown, not zero", "`gh pr checks <PR>`", "not only the required"):
        assert phrase in collect, phrase
    triage = section["Triage"]
    for phrase in ("fix;", "disagree, with a drafted reason", "outside the task, under shared rule 11",
                   "by the defect at its line", "infra or flaky", "asked for but not done", "asks for no change",
                   "no action"):
        assert phrase in triage, phrase
    assert "test-first" in section["Fix"] and "Run `review` on the fix diff at the level `implement` step 7 gives" in section["Fix"]
    assert "`implement` step 8" in section["Fix"]
    assert "with its output" in section["Verify"] and "shared rule 4" in section["Verify"]
    drafts = section["Drafts"]
    assert "one reply per listed thread, review body and conversation comment, a `no action` item and a bot's comment included; none for a check" in drafts
    assert "`Written by an AI agent.` in English" in drafts and "in the conversation only" in drafts
    assert "Post nothing" in drafts
    push_text = section["Push"]
    for phrase in ("wait for a yes", "`pr` step 1", "`headRefOid` again", "stop and say so", "without force",
                   "remote head equals the local head"):
        assert phrase in push_text, phrase


def test_implement_revise_brings_the_head_here_and_pushes_only_to_its_branch():
    body = raw("templates/implement-revise.md")
    pr = " ".join(body.split("## Resolve the PR")[1].split("## Spec")[0].split())
    assert "maintainerCanModify" in pr
    assert pr.index("`gh pr checkout <PR>`") < pr.index("`git rev-parse HEAD`")
    assert "`git fetch <remote> <headRefName>`" in pr and "`git merge --ff-only <remote>/<headRefName>`" in pr
    push = " ".join(body.split("## Push")[1].split())
    assert "`isCrossRepository`" in push and "`maintainerCanModify`" in push and "keep the commits local" in push
    assert "`git push <remote> HEAD:<headRefName>`" in push
    assert not re.search(r"git push(?! <remote> HEAD:<headRefName>)", body)
    assert "whose URL is the head's" in push and "`git remote -v`" in push


def test_implement_revise_sends_a_red_verification_back_to_fix():
    body = raw("templates/implement-revise.md")
    verify = " ".join(body.split("## Verify")[1].split("## Drafts")[0].split())
    assert "back to § Fix for that item" in verify
    assert "reported as not fixed, with its output" in verify


def test_orchestrate_delivery_lives_in_the_roles_template():
    orchestrate = text("mods/roles/modes/orchestrate.md")
    assert "4. At the gate after `ship`, follow `templates/delivery.md` (this mod's folder)." in orchestrate
    assert "stages/delivery.json" not in orchestrate
    delivery = text("mods/roles/templates/delivery.md")
    for line in ("saved to `stages/delivery.json` and never done twice",
                 "`push`, once the repository's own test command passes on the branch's tip",
                 "The merge, a production deploy, and the acceptance stay the user's"):
        assert line in delivery


def test_a_push_at_the_gate_after_ship_runs_the_pr_pre_flight_first():
    pointer = "follow `templates/push-preflight.md` (this mod's folder)."
    gate = text(TEAM_MD).split("- The gate after `ship` is the delivery")[1].split("4. ")[0]
    assert "Before each push of yours, " + pointer in gate
    push = text("mods/roles/templates/delivery.md").split("- `push`,")[1].split("- `pr`,")[0]
    assert "and then `templates/push-preflight.md` (this mod's folder) lets it go;" in push
    assert "do in this order the ones `covers` lists, and no other, each by a subagent" in text(
        "mods/roles/templates/delivery.md")
    pre = text("mods/roles/templates/push-preflight.md")
    for part in ("Read `stages/build.json`. In its `worktree`, check that the branch checked out is its `branch` and "
                 "that `HEAD` is its `sha`. Either differs: push nothing",
                 "`team.md`'s gate after `ship`, `templates/delivery.md`'s `push`, and "
                 "`templates/orchestrate-auto.md`'s light-item push run this before each push.",
                 "The base is `covers.pr.base` when the alignment page, or under `orchestrate auto` the item's "
                 "`stages/covers.json`, names one, else the one `modes/pr.md` step 1 (the skill's folder) picks. A "
                 "page that covers only the push still covers only the push.",
                 "Start one read-only subagent in that worktree. It runs `modes/pr.md` step 1 against that base, with "
                 "that `HEAD`, and none of its later steps", "returns `{blockers, reported, questions}`",
                 "a conflict, a sequence-number clash, a diverged remote branch, or a merged PR that already does the "
                 "item", "You never run or judge the check yourself (`team.md` setup step 4).",
                 "With no `blockers` and no `questions`, the push may go. Otherwise push nothing and take both to the "
                 "user", "the push goes on only on their word",
                 "and wait; on their word, start again from this step.",
                 "Say `reported` in the push's report, one line per check.",
                 "The pull request's body lists, above its sections, the blockers the user let through."):
        assert part in pre, part


def test_team_build_and_review_live_in_the_roles_templates():
    team = text(TEAM_MD)
    assert "- `build`: follow `templates/build.md` (this mod's folder)." in team
    assert "- `review`: follow `templates/review-round.md` (this mod's folder)." in team
    assert "One worktree and branch for the item" not in team and "described `panel: <item>`" not in team
    build = text("mods/roles/templates/build.md")
    for line in ("One worktree and branch for the item, kept across rounds.",
                 "write `stages/build.json` (`repo`, `worktree`, `branch`, `base`)",
                 "`roles.py relevel <item> --code` before `review`"):
        assert line in build
    review = text("mods/roles/templates/review-round.md")
    for line in ("Add `--fail` when any role's `verdict` is `fail`",
                 "the next `build` gets that file in `request_source`",
                 "a question it leaves is the user's (`team.md` step 4)"):
        assert line in review


def test_team_role_variables_live_in_the_roles_template():
    team = text(TEAM_MD)
    assert ("with one `--var` for each name in the role's `vars` and no other, valued as `templates/role-vars.md` "
            "(this mod's folder) says.") in team
    moved = "`request_source` is the request, `stages/decisions.md`, and `stages/notes.md`"
    assert moved not in team
    variables = text("mods/roles/templates/role-vars.md")
    for line in (moved + ", plus the `stages/` replies of earlier stages, by path;",
                 "`rules` the repository's rule files, or `none`;",
                 "`diff` and `workdir` come from `stages/build.json`;",
                 "`signals` is the plan role's `signals`, else what the request or the user names (unknown: ask at "
                 "the gate after `ship`)."):
        assert line in variables, line


FRESH_INPUTS = ("- At the stage named `review`, the `reviewer` role's `request_source` is only the request and the "
                "scope stage's reply, by path, never `stages/decisions.md`, `stages/notes.md`, or a plan reply; at "
                "level 1, which has no scope stage, the request alone. `context_reviewer` gets the same `request_source`.")
CONTEXT_INPUTS = ("- `context`, which only `context_reviewer` takes, is the latest plan reply, `stages/decisions.md`, "
                  "and `stages/notes.md`, by path, each only when it exists, else `none`; never the dev's reply or an "
                  "earlier stage's findings.")
WIDENED = ("On a yes to widen the scope at `review` (`team.md` step 4), also append the user's answer, in their words, "
           "to `stages/scope-widened.md`; while that file exists, it is in the `request_source` of both `reviewer` "
           "and `context_reviewer`.")


def test_team_gives_the_fresh_reviewer_no_context_and_the_context_reviewer_the_plan_decisions_and_notes():
    variables = text("mods/roles/templates/role-vars.md")
    assert "`request_source` is the request, `stages/decisions.md`, and `stages/notes.md`" in variables
    for line in (FRESH_INPUTS, CONTEXT_INPUTS, WIDENED):
        assert line in variables, line
    review = text("mods/roles/templates/review-round.md")
    for line in ("That file opens with one line per role of the stage, `<role>: <verdict>`, before what failed.",
                 "What the user is shown lists each reviewer's `verdict` next to its role; the stage passes only "
                 "when every verdict is `pass` (`done` refuses otherwise).",
                 "the panel subagent also gets the `context_reviewer`'s `context` as its CONTEXT"):
        assert line in review, line


def test_team_plan_review_lives_in_the_roles_template():
    team = text(TEAM_MD)
    assert "- `plan-review`: follow `templates/plan-review.md` (this mod's folder)." in team
    assert "`stages/<n>-plan.md`" not in team
    plan_review = text("mods/roles/templates/plan-review.md")
    for line in ("Its `plan` is `stages/<n>-plan.md`, which you write with only the `steps`, `files`, and `checks` "
                 "of the plan role's reply",
                 "never the plan role's reply, the refine reply, or `stages/notes.md`",
                 "while `status` lists `refine` as done and its gate after `refine` with `by` `refine` as passed",
                 "On a `fail`, write the flaws to `stages/<n>-findings.md`",
                 "`done ... --fail` sends the plan back once, that file in the plan role's `request_source`",
                 "otherwise `done` without `--fail`, and the gate shows the flaws left."):
        assert line in plan_review, line


def test_team_saves_each_reply_through_roles_reply_and_takes_scope_check_findings_to_the_user():
    team = text(TEAM_MD)
    for line in ("except a refusal from `reply` that is step 3's case",
                 "(`start`, `next`, `done`, `gate`, `reopen`, `relevel`, `status`, `align`, `reply`, `drop`)",
                 "Pipe each reply, as it came, to `roles.py reply <item> <stage> <role> --n <n>`",
                 "A reply it refuses with `nothing was saved` is a reply that is not the JSON `brief` asked for",
                 "A refusal saying another session recorded it: run `next` again.",
                 "a `stopped` waits until step 4 asked about any saved `blocking` finding",
                 "`scope_check` is not anything else",
                 "asking whether to widen the scope",
                 "goes to the user once every role of the stage has a saved reply or a second refusal, before `done`",
                 "On a yes, `roles.py resume <item>` first when the stage is `stopped`; rename each reply saved for that "
                 "stage and `<n>` to `stages/<n>-<stage>-<role>.replaced.json`, so neither `done` nor a resume counts it; "
                 "then start that stage's roles again.",
                 "Record a role's second refusal, which stops the stage, only once every other role of the stage has "
                 "replied and its reply is piped",
                 "A reply from a role started before the yes is not piped",
                 "On a no, record `done` (with `--fail` when a review verdict is `fail`) and the item goes on inside "
                 "its scope;",
                 "when a role's reply was refused twice, step 3's `stopped` holds the stage instead",
                 "Only from the reply that `done` keeps",
                 "a yes drops those taken from the replaced reply",
                 "with the reply saved by `reply`"):
        assert line in team, line
    assert "Save each reply as it came" not in team


def test_go_on_reviewers_check_each_reply_and_take_a_blocking_finding_to_the_user():
    rules = text("mods/roles/templates/go-on-reviews.md")
    for line in ("`roles.py reply <item id> review <role> --check --level <n> [--text-only]`",
                 "start that reviewer again once",
                 "start no reviewer for that attempt while the ask is open, after a resume included",
                 "asking whether to dispatch the item again or skip it",
                 "unless the answer is to dispatch again, `skip <run> <item> --reason <the refusal>` in that same "
                 "turn, before Loop step 5",
                 "no reviewer starts for that attempt meanwhile, after a resume included",
                 "a reply from a reviewer started before the yes is not recorded",
                 "`release <run> <attempt> --reason <the refusal>`, which spends no review round",
                 "`scope_check`", "whether to widen the scope", "`note --item <id> --text <their words>`",
                 "On a yes, record no verdict from those replies",
                 "an open panel question still waits, and the gate after `review` still holds a pass",
                 "`text_only` roles when every file the attempt's diff changes is `.md` or `.rst`, else `roles`, and "
                 "start them together",
                 "`reviewer`'s and `context_reviewer`'s `request_source` is `request/<item id>.md` in the run's `dir`: "
                 "write it once, before the item's first reviewer starts, from its row in `plan.json` and the ticket or "
                 "spec path the row or `notes.md` names, and never leave it empty; other roles keep what they got.",
                 "`context_reviewer`'s `context` is `context/<item id>.md` in the run's `dir` and the run's "
                 "`notes.md`",
                 "the item's `notes` and each `answered` entry whose `item` is its id",
                 "write it again before any later start",
                 "Write to the one findings file, first one line per reviewer, `<role>: <verdict>`, then every entry",
                 "gets that context file and the run's `notes.md` as its CONTEXT"):
        assert line in rules, line


def test_team_runs_the_confidence_check_and_takes_its_refusal_to_the_user():
    team = text(TEAM_MD)
    for line in ("`reply`, `drop`), `confidence` too, runs with no `--dir`",
                 "`roles.py confidence <item> --repo <repo>`", "not `stages/build.json`",
                 "is not a failing check", "setup step 2", "`--clear <id> --by user",
                 "`reopen <item> situate`", "show its `inferred` at the next gate"):
        assert line in team, line


def test_team_sends_each_failure_through_a_class_and_waits_on_a_stopped_item():
    team = text(TEAM_MD)
    for line in ("runs with no `--dir`, and so does `resume`",
                 "`roles.py done <item> <stage> --n <n> --fail --kind schema --role <role> --note <why>`",
                 "With a reply saved for this `<n>`, do not start that role again",
                 "`done ... --fail --kind limit --wait <its retry-after seconds>`", "once `next`'s `wait_until` is past",
                 "`--kind auth`", "`--kind base-moved`", "none of them a `fail` verdict",
                 "`stopped`: tell the user its `class`, its `stage`, and, for `schema`, its `role`",
                 "`roles.py resume <item>` only on their word",
                 "a `stopped` item",
                 "a `stopped` waits until step 4 asked about any saved `blocking` finding; with none saved for the "
                 "stage, it goes to the user at once"):
        assert line in team, line
    for gone in ("started again once", "a second one stops the item", "a second stops the item",
                 "orchestrate go", "go result", "go wait"):
        assert gone not in team, gone


def test_orchestrate_puts_its_handling_of_a_stopped_item_in_the_differences_table():
    orchestrate = raw("mods/roles/modes/orchestrate.md")
    table = orchestrate.split("## Differences")[1].split("## Profile")[0]
    row = next(line for line in table.splitlines() if "`stopped`" in line)
    assert row.startswith("| `team.md` | A `stopped` item waits for the user, and `roles.py resume <item>` runs on "
                          "their word |")
    assert "a `schema` stop is `go result <item> failed` at once, with no wait and no resume" in row
    assert "only a `limit` stop or an `auth` pause waits for the user" in row


def test_orchestrate_differences_name_team_md_and_the_default_profile_without_overclaiming():
    orchestrate = raw("mods/roles/modes/orchestrate.md")
    table = orchestrate.split("## Differences")[1].split("## Profile")[0]
    assert "as `team <item>`" not in table and "| `team` |" not in table
    covers = next(line for line in table.splitlines() if "`alignment_covers_pr`" in line)
    assert "the `default` profile" in covers
    page = next(line for line in table.splitlines() if "`alignment: true`" in line)
    assert "with no page is gone" not in page and "(1-2 in the shipped map" in page
    assert "`team`" not in orchestrate
    assert "pointing to `lead`" not in table and "pointing to `lead`" not in raw("mods/roles/templates/team.md")
    assert "is answered from `todo.md` and each item's `status`" in text("mods/roles/templates/team.md")


def test_readme_skill_md_and_the_unreleased_changelog_name_no_team_command():
    root = SKILL.parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    for gone in ("/jsmd team", "team who", "as `team` does"):
        assert gone not in readme, gone
    assert "`/jsmd orchestrate who [level]` prints who is on the team" in " ".join(readme.split())
    assert "`team`" not in raw("SKILL.md")
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    unreleased = " ".join(changelog.split("## 0.12.0")[0].split())
    assert "`team` and the push" not in unreleased
    assert ("`team` is no longer a command; `/jsmd orchestrate <item>` runs one item and `/jsmd orchestrate who "
            "[level]` replaces `team who`") in unreleased
    assert "`team`'s gate with no page is gone" in unreleased


def test_orchestrate_phase_one_holds_an_auth_or_limit_item_only_once_done_recorded_it():
    go = " ".join(raw("mods/roles/templates/orchestrate-go.md").split())
    two = go.split("## Steps")[1].split("2. ")[1].split("3. ")[0]
    assert ("an `auth` pause or a `limit` stop, once `done ... --fail --kind` recorded it as `templates/team.md` says, holds "
            "only its item") in two


def test_changelog_says_a_waiting_limit_is_a_run_with_wait_until():
    changelog = " ".join((SKILL.parents[1] / "CHANGELOG.md").read_text(encoding="utf-8").split())
    assert "`next` reports a held item as `stopped`" not in changelog
    assert ("`next` reports an item stopped by `schema`, `auth`, or a third `limit` as `stopped`, and one waiting "
            "on a `limit` as `run` with `wait_until`") in changelog


def test_orchestrate_routes_each_failure_class_by_its_table():
    go = raw("mods/roles/templates/orchestrate-go.md")
    rows = {kind: next(line for line in go.splitlines() if line.strip().startswith(f"| `{kind}` |"))
            for kind in ("schema", "limit", "auth", "base-moved")}
    assert "`go result <item> failed`" in rows["schema"] and "never" not in rows["schema"]
    for kind in ("limit", "auth", "base-moved"):
        assert "never `go result <item> failed`" in rows[kind], kind
    for kind in ("limit", "auth"):
        assert "`roles.py resume <item>` and `go resume`" in rows[kind], kind
    steps = " ".join(go.split("## Steps")[1].split())
    two, three, five = (steps.split(f"{n}. ")[1].split(f"{n + 1}. ")[0] for n in (2, 3, 5))
    for step in (two, three):
        assert "an `auth` pause or a `limit` stop" in step, step
    assert "a stage failed twice" not in five
    assert "an item `next` reports `stopped`, go by the table below" in five
    assert "`go result <item> failed`; one that reaches the delivery, `go result <item> ok`" in five


def test_who_lives_in_orchestrate_not_team():
    orchestrate = text("mods/roles/modes/orchestrate.md")
    for line in ("## who [level]", "`roles.py list [--level <n>]`", "/jsmd orchestrate who [level]",
                 "`who`: the table is printed.", "with `--profile <name>`, pass it to `list`"):
        assert line in orchestrate, line
    team = text(TEAM_MD)
    assert "## who" not in team and "team who" not in team


def test_team_is_a_roles_template_not_a_mode():
    rows = re.findall(r"^\| `([a-z][a-z-]*)` \|", raw("mods/roles/modes.md"), re.MULTILINE)
    assert rows == ["orchestrate"]
    assert not (SKILL / "mods/roles/modes" / "team.md").exists()
    assert len(raw("mods/roles/templates/team.md").splitlines()) <= 120
    assert ("`/jsmd team <item>` or `/jsmd team who [level]` gets one line naming `/jsmd orchestrate <item>` or "
            "`/jsmd orchestrate who [level]`, and nothing starts.") in text("mods/roles/rules.md")
    assert "`templates/team.md` (this mod's folder)" in text("mods/roles/modes/orchestrate.md")
    stale = [str(path.relative_to(SKILL)) for path in SKILL.glob("mods/**/*") if path.is_file()
             and path.suffix in (".md", ".json", ".py") and "modes/team.md" in path.read_text(encoding="utf-8")]
    assert stale == []


@pytest.mark.parametrize("rel", ["mods/roles/modes/orchestrate.md", "mods/roles/templates/orchestrate-go.md",
                                 "mods/roles/templates/orchestrate-config.md",
                                 "mods/roles/templates/orchestrate-auto.md"])
def test_orchestrate_prose_lines_fit_in_120_columns(rel):
    lines = raw(rel).splitlines()
    assert [n for n, line in enumerate(lines, 1) if len(line) > 120 and not line.lstrip().startswith("|")] == []


def test_orchestrate_go_and_config_live_in_the_roles_templates_and_leave_15_lines_free():
    orchestrate = raw("mods/roles/modes/orchestrate.md")
    assert len(orchestrate.splitlines()) <= 105
    flat = " ".join(orchestrate.split())
    assert "## go <item> ... Follow `templates/orchestrate-go.md` (this mod's folder)." in flat
    assert "## config Follow `templates/orchestrate-config.md` (this mod's folder)." in flat
    assert "(`templates/orchestrate-go.md` step 5's table)" in flat
    assert "go overlap" not in orchestrate and "profile try" not in orchestrate
    go = text("mods/roles/templates/orchestrate-go.md")
    for line in ("run it as `modes/orchestrate.md` step 2 does", "write its page (`modes/orchestrate.md` step 3)",
                 "a change is handled as `modes/orchestrate.md` step 3 says",
                 "or `modes/orchestrate.md` step 4's delivery"):
        assert line in go, line
    config = text("mods/roles/templates/orchestrate-config.md")
    for line in ("Ask `templates/profile-questions.md` (this mod's folder) in its order",
                 "start from `roles.py profile show <name>`", "`roles.py profile try <name>` with the profile on stdin",
                 "`scripts/config.py set mods.roles.settings.profiles.<name> '<json>'`"):
        assert line in config, line
    assert "Used by `templates/orchestrate-config.md`." in text("mods/roles/templates/profile-questions.md")


def test_orchestrate_go_asks_roles_py_before_each_build_whether_it_overlaps():
    steps = " ".join(raw("mods/roles/templates/orchestrate-go.md").split("## Steps")[1].split())
    four = steps.split("4. ")[1].split("5. ")[0]
    for part in ("`max_parallel` items at once when `parallel` is true and `git.worktree.use` is not `never`",
                 "each in its own worktree", "else one by one", "Before each `build`,",
                 "`roles.py go overlap <item> --run <id> --cwd <repo>`", "`--dir`", "`--request <path>`",
                 "while fewer builds run than that cap", "on `build: true` start it",
                 "on `parallel: false` start no other build until it ends",
                 "on `build: false` show its `line` as it is, go on with the other items,",
                 "ask again once a build is done or an item ends"):
        assert part in four, part
    assert "one after the other when their plans name the same files" not in steps


# orchestrate auto (SKILLS-36)

AUTO = "mods/roles/templates/orchestrate-auto.md"


def auto_step(n):
    """Step n of the template's ## Steps, flattened."""
    steps = " " + " ".join(raw(AUTO).split("## Steps")[1].split("## status")[0].split())
    found = steps.split(f" {n}. ")[1].split(f" {n + 1}. ")[0] if n < 12 else steps.split(" 12. ")[1]
    if n == 3:  # step 3 points to its own template, read here as part of it
        found += " " + " ".join(raw(AUTO.replace("auto.md", "auto-queue.md")).split("\n", 4)[4].split())
    return found


def auto_section(name):
    return " ".join(raw(AUTO).split(f"## {name}\n")[1].split("\n## ")[0].split())


def test_orchestrate_auto_finds_only_this_chats_run():
    one = auto_step(1)
    for part in ("Only an id this chat holds (opened, or named by the user, in this chat) is this chat's run",
                 "never take a found run as this chat's unasked",
                 "under `auto` and `stop` list each open run whose `limit.from` is `run` (id, items, `opened_at`) and "
                 "ask in the plan box whether one is this chat's", "change nothing before the answer",
                 "Under `status` with no id held, show those runs and change nothing.",
                 "None found: under `auto`, open the day (step 2); under `status` and `stop`, say no auto run is open "
                 "and change nothing.",
                 "Never wait on, close, or ask about a run the user did not name as this chat's."):
        assert part in one, part


def test_orchestrate_auto_day_table_names_done_when_and_covered_targets():
    two = auto_step(2)
    for part in ("Show one table: item, class, level, `done when` (step 3), and, for each light item (its level, in "
                 "`roles.py list --profile <name>`, has no alignment gate and no `ship` stage: levels 1-2 in the "
                 "shipped map) when that list shows `alignment_covers_pr` on, the branch, remote and base its yes "
                 "covers. Both last columns are required.",
                 "one that cannot be known is shown `unknown` and is not covered",
                 "each `scripts/todo.py limits` count at or over its limit",
                 "each light item gets `stages/covers.json` with the targets its row showed",
                 "(`push.branch`, `push.remote`, `pr.base`), an unknown key left out",
                 "an edit is a yes to the edited set (rule 7)"):
        assert part in two, part


def test_orchestrate_auto_opens_every_run_with_max_minutes_600():
    two = auto_step(2)
    assert "`roles.py go open --profile <name> --max-minutes 600 <item> ...`" in two
    assert "N is 600 for every auto open, never left out, never `go_on.limits.max_minutes`" in two
    flat = text(AUTO)
    assert flat.count("go_on.limits.max_minutes") == 1
    assert "go open --profile" in flat and "go open --profile <name> <item>" not in flat


def test_orchestrate_auto_starts_only_items_with_no_state():
    two, three = auto_step(2), auto_step(3)
    assert ("`roles.py start` each item with no state; an item with a state (step 3's state read finds one) "
            "goes on with `next`, never `start`") in two
    assert "then as step 2 (`start` only with no state," in three


def test_orchestrate_auto_queue_reads_each_source_by_its_own_ready_test():
    three = auto_step(3)
    for part in ("an item passing `## Ready` of `templates/backlog.md`",
                 "leaving out one whose `blocked` names an item not finished and one with `taken` set",
                 "Leave out an item `scripts/todo.py status` reports `blocked` or `waiting`, and any line under "
                 "`## Waiting`",
                 "leave out an item in another open run `go show` lists",
                 "an item whose state read is `finished` or `dropped`", "each id already in this run's `items`",
                 "State read: `roles.py status <id> --read-only`; when it answers `started: false` and the taskdocs "
                 "mod is on, `taskdocs.py where <id> --read-only` and, when its `dir` is not null, the same status "
                 "with `--dir <that dir>`",
                 "Before any `go ask` about a queue item, read the run's asks about it in the same box: one open, ask "
                 "nothing more; one answered no, leave the item out for this run.",
                 "take each id once across the two files",
                 "An item failing its test goes to the refine box with what it lacks, and is not run.",
                 "Read the queue again each time an item ends or parks.",
                 "A new ready item after the yes goes to the plan box, batched, with its row and `go ask <item> --box "
                 "plan`", "On its own yes `go add <item> --run <id>`", "never under the morning yes"):
        assert part in three, part


def test_orchestrate_auto_has_three_boxes():
    four = auto_step(4)
    for part in ("Three boxes, the only messages to the user besides step 8",
                 "plan: the day table, runs to identify (step 1), new items with their rows, and alignment pages",
                 "refine: items failing their ready test, `blocking` scope_check findings, the product, scope, or "
                 "priority questions `team.md` step 4 sends, and each refine stage's ask (`templates/refine.md` steps "
                 "1 and 3), level 5's gate after `refine`, when the profile keeps it, in the same entry",
                 "review: open PRs with the review stage's verdicts, parked items with their reasons, the delivery gate "
                 "after `ship` of any other item, a light item's target unknown or changed, a light item's push and "
                 "PR waiting for their own yes (step 5), a `watch` `yellow` or `red` (`team.md` step 3), a run limit "
                 "reached, and the merge, deploy, tracker update and messages the user still owes",
                 "`go ask <item> --box <box> --text <question> --run <id>`",
                 "`go answer <n> --text <reply> --run <id>`", "with no `<item>` for one about the whole run (a limit)",
                 "An item is free when the run has no `stop` and no open ask with no item, and the item has no open "
                 "ask, is not parked, has no result, does not wait at a gate with `who` `user` or an `auth` pause or a "
                 "`limit` stop, and its `next` is `run` (any `wait_until` past), `confidence`, or a gate whose `who` "
                 "is a role, passed or asked as `templates/refine.md` says.",
                 "One wait covers the whole run: `go wait` only once no item is free, and `go resume` as soon as one "
                 "is",
                 "a box sent while other items still work starts no wait",
                 "a `go wait` refused as already waiting means the wait is open",
                 "Any other gate `next` stops at with `who` `user`",
                 "goes in the plan box when it comes before `build`, else in the review box"):
        assert part in four, part


def test_orchestrate_auto_levels_1_2_push_under_alignment_covers_pr():
    five = auto_step(5)
    for part in ("With `alignment_covers_pr` on, at `finished`: compare `stages/covers.json` with "
                 "`stages/build.json`'s `branch` and `base` and the branch's remote.",
                 "run `templates/delivery.md`'s `push` and `pr` bullets as if `covers` listed exactly those two, with "
                 "no `review` bullet", "A key missing or a value changed: push nothing; the review box shows both values",
                 "on it, write the values they confirmed to `stages/covers.json` before the push, so push-preflight "
                 "reads them",
                 "With the option off the push and PR of a light item wait for the user's own yes in the review box, "
                 "the targets they confirm written to `stages/covers.json` the same way; any other item's go through `templates/delivery.md` at its gate after `ship`, unchanged."):
        assert part in five, part


def test_orchestrate_auto_parks_and_returns():
    six, seven = auto_step(6), auto_step(7)
    for part in ("Park, never `failed` (the breaker)", "rounds exhausted, a failing test or check",
                 "a push-preflight step 1 mismatch", "with both values as its reason",
                 "`go result <item> parked --reason <why> --run <id>`"):
        assert part in six, part
    for part in ("`stopped`: `roles.py resume <item>`", "`roles.py relevel <item> --more-rounds <n>`",
                 "`relevel --level`", "`roles.py reopen <item> <stage> --note <why>` with the done stage",
                 "`reopen` takes only a done stage", "Then, only when `go show` lists the item in `parked`, `go unpark <item> --run <id>`",
                 "a `stopped` item that was never parked needs only `roles.py resume <item>`",
                 "its build asks `go overlap` again"):
        assert part in seven, part


def test_orchestrate_auto_only_auth_interrupts():
    eight = auto_step(8)
    assert "Only an `auth` pause calls the user outside a box, waiting as step 4 says" in eight
    assert "but a `limit` at `stopped` waits in the review box" in eight


def test_orchestrate_auto_handles_its_limit():
    nine = auto_step(9)
    for part in ("when `go show`'s `stop` is `minutes` or `breaker`, start no stage, let those under way end",
                 "ask in the review box, with no `<item>`, whether to go on past which limit (600 minutes, or the "
                 "breaker)",
                 "`go extend --run <id>` with `--minutes 600` for the minutes and `--reset-breaker` for the breaker "
                 "(both only when both were reached and the yes covers both), and go on in the same run, its asks, "
                 "parked items, and `taken` items kept"):
        assert part in nine, part


def test_orchestrate_auto_wakes_on_go_on_check_and_never_polls():
    ten = auto_step(10)
    assert "a harness check-in every `go_on.check` minutes (default 30;" in ten
    assert "its prompt naming the run id" in ten and "Never sleep or poll." in ten


def test_orchestrate_auto_closes_only_with_nothing_open():
    eleven = auto_step(11)
    assert ("`go close` only when no ask has `answer` null, no item waits at a gate, none is parked, and every item "
            "is finished, failed, or dropped;") in eleven
    assert "Else the run stays open, the check-in stays, and the turn ends." in eleven


def test_orchestrate_auto_status_and_stop():
    status, stop = auto_section("status"), auto_section("stop")
    assert "Step 1's run; change nothing." in status
    for part in ("step 3's state read for each item", "an open ask, a parked reason, a `wait_until`",
                 "per box its open asks with their `n`"):
        assert part in status, part
    for part in ("with none held, ask as step 1 says and change nothing",
                 "Start no new item or stage, let the stage under way end", "delete the check-in",
                 "`go close` when step 11's conditions hold; else `go wait` (unless already waiting) and leave the run "
                 "open", "resumes them with `next`, never `start`"):
        assert part in stop, part


def test_orchestrate_auto_keeps_rule_7_and_never_calls_go_on():
    twelve = auto_step(12)
    assert "Never merge, deploy, write a tracker, or send a message (rule 7)" in twelve
    assert "Never call `go-on`." in twelve
    assert len(raw(AUTO).splitlines()) <= 120


def test_orchestrate_mode_lists_auto_status_and_stop():
    orchestrate = raw("mods/roles/modes/orchestrate.md")
    head = " ".join(orchestrate.split("## Differences")[0].split())
    for verb in ("`/jsmd orchestrate auto`", "`/jsmd orchestrate status`", "`/jsmd orchestrate stop`"):
        assert verb in head, verb
    flat = " ".join(orchestrate.split())
    assert "## auto Follow `templates/orchestrate-auto.md` (this mod's folder)." in flat
    assert "## status Follow `templates/orchestrate-auto.md` `## status` (this mod's folder)." in flat
    assert "## stop Follow `templates/orchestrate-auto.md` `## stop` (this mod's folder)." in flat
    stop_when = " ".join(orchestrate.split("## Stop when")[1].split("## Pitfalls")[0].split())
    assert "`auto`: the turn ends with the run closed or open as the template's step 11 says" in stop_when
    assert "`auto`" in " ".join(raw("mods/roles/modes.md").split())


def test_changelog_unreleased_has_the_auto_line():
    changelog = (SKILL.parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
    flat_log = " ".join(changelog.split())
    assert "`roles` mod: `/jsmd orchestrate auto` runs the day on its own" in flat_log
    assert "`/jsmd orchestrate status`" in flat_log and "`/jsmd orchestrate stop`" in flat_log
    readme = " ".join((REPO / "README.md").read_text(encoding="utf-8").split())
    assert "`/jsmd orchestrate auto` runs the day on its own" in readme


# Lessons from pstack (refs/notes/pstack.md)

def test_review_panel_findings_carry_a_proof_the_refuter_reruns():
    panel = text("templates/review-panel.md")
    assert '"proof": "run: <command> | trace | none (a Standards or Spec finding)"' in panel
    assert "For a `run` claim, rerun its command first: `holds` needs that output" in panel
    assert "A `trace` claim `holds` only when you showed it happening yourself." in panel
    assert "each finding tagged with its roles and each defect with its proof" in panel


def test_reviews_at_levels_4_and_5_name_what_safety_rests_on():
    assert "At levels 4 and 5 the `Safety rests on` line" in text("templates/review-report.md")  # moved from review.md
    report = text("templates/review-report.md")
    assert "`Safety rests on: <fact> · <rung> · <proof>`" in report
    for rung in ("`asserted`", "`cited`", "`traced`", "`ran`", "`reproduced`"):
        assert rung in report, rung
    assert "below `ran`, keep it and add `unproven`" in report
    assert "An `unproven` fact in a change rated high on any axis is also a finding of severity `high`." in report


def test_investigate_attacks_the_premise_and_proves_the_fix():
    steps = text("modes/investigate.md")
    for part in ("write down how a correct and a broken run each end, then reproduce twice from a clean start",
                 "Before adding a guard, retry, or catch where the symptom shows, find what wrote the bad value",
                 "When two fixes have failed, list what both took for granted and test that first",
                 "If three fixes have already failed, say so and question the design",
                 "on the base commit, where it must fail, and, once a fix exists, on it, where it must pass"):
        assert part in steps, part
    assert "list what the failed attempts took for granted and test that before changing code" in text(
        "templates/go-on-brief.md")


def test_retro_checks_bite_and_unenforced_rules_get_a_check():
    retro = text("modes/retro.md")
    assert "run it on the moment it came from (that commit, input, or command); drop it if it passes there" in retro
    assert "The repo stays untouched until the user picks." in retro
    assert "with nothing enforcing it gets a check, not new wording, and ranks first" in retro


def test_roles_plan_reviewer_probes_and_reviewer_flags_tests_tied_to_internals():
    plan = text("mods/roles/prompts/plan_reviewer.md")
    assert "Start the evidence with `ran:`" in plan and "a flaw you can only argue goes in `not_checked`" in plan
    assert "runs in your own `mktemp -d` folder" in plan
    assert "a refactor keeping the behaviour would leave each new test green" in text("mods/roles/prompts/reviewer.md")


def test_validate_before_the_merge_hands_on_to_the_merge_then_watch():
    body = raw("modes/validate.md")
    last = " ".join(body.rstrip().split("\n\n")[-1].split())
    assert last.startswith("Next:")
    assert "`retro`" in last and "hard" in last[last.index("`retro`"):]
    retro = last.index("`retro`")
    assert 0 <= last.index("the merge") < last.index("`watch`") < retro
    assert re.search(r"\bevery criterion\b[^.]*\bbefore the merge\b[^.]*`watch`", last)
    assert "step 7" in last and "rejection" in last
    step7 = body.split("7. Close or loop.")[1].split("## Stop when")[0]
    bullet = next(" ".join(b.split()) for b in re.split(r"^   - ", step7, flags=re.MULTILINE)
                  if b.startswith("Every criterion accepted before the merge"))
    assert "`back <id>`" in bullet and "accepted; merge, then watch" in bullet
    assert "do not run `done`" in bullet and "`watch close` runs it" in bullet
    assert "without asking the requester again" in bullet
    first = next(" ".join(b.split()) for b in re.split(r"^   - ", step7, flags=re.MULTILINE)
                 if b.startswith("Every criterion accepted after the merge"))
    assert "`done <id>`" in first
    assert "has not accepted it yet" in raw("modes/watch.md").rstrip().split("\n\n")[-1]


def test_watch_close_finishes_an_item_accepted_before_the_merge():
    close = " ".join(raw("modes/watch.md").split("## close")[1].split("## Stop when")[0].split())
    assert "accepted; merge, then watch" in close and "`done <id>`" in close
    assert "answer" in close and "shared rule 7" in close and "yes" in close
    assert close.index("accepted; merge, then watch") < close.index("`done <id>`") < close.index("yes")


def test_triage_writes_out_of_scope_and_tracker_state_only_after_the_yes():
    steps = re.split(r"^## Stop when", raw("modes/triage.md"), flags=re.MULTILINE)[0]
    numbered = {int(n): " ".join(body.split())
                for n, body in re.findall(r"^(\d+)\. (.+?)(?=^\d+\. |\Z)", steps, re.MULTILINE | re.DOTALL)}
    wait = next(n for n, body in numbered.items() if "wait" in body.lower())
    before = " ".join(numbered[n] for n in numbered if n < wait)
    write = r"\b(?:writes?|updates?|creates?|adds?)\b[^.;]*`\.out-of-scope/`"
    assert not re.search(write, before), before
    after = " ".join(numbered[n] for n in numbered if n > wait)
    assert "`.out-of-scope/`" in after and "after the yes" in after.lower()
    assert "state" in after and "tracker" in after and "category" in after
    scope = re.search(r"[^;:]*`\.out-of-scope/`", after).group(0)
    assert "out-of-scope" in scope and "enhancement" in scope and "for each" not in scope
    assert "posted as a comment" in " ".join(numbered.values())
    assert "`wontfix`" in after and "reason" in after and "comment" in after
    assert "the confirmed items are applied" in text("modes/triage.md").split("## Stop when", 1)[1]


def test_remote_mod_puts_the_routers_question_on_the_pending_line():
    rules = text("mods/remote/rules.md")
    ending = next(b for b in re.split(r" (?=- )", rules) if "`Pending` line" in b)
    for case in ("question", "suggested mode", "`conduct.offer: suggest`", "never-unasked"):
        assert case in ending
    assert "the block stays last" in ending


def test_router_chain_sentence_follows_implement_next():
    assert "implement → review → pr" not in text("SKILL.md")
    router = text("templates/router-cases.md").split("## After a mode")[1].split("## Four options")[0]
    assert "implement → review → pr" not in router
    assert "tickets → implement → pr → watch" in router
    chain = router[router.index("tickets → implement"):].split(". ")[0]
    assert re.search(r"`implement`[^;]*`review`[^;]*`pr`", chain), chain
    assert re.search(r"^Next: `pr`", raw("modes/implement.md"), re.MULTILINE)


def test_watch_next_offers_at_most_two_modes():
    last = raw("modes/watch.md").rstrip().split("\n\n")[-1]
    assert last.startswith("Next:")
    assert set(re.findall(r"`([a-z-]+)`", last)) == {"validate", "retro"}
    assert "accepted before the merge and was hard" in " ".join(last.split())


def test_the_routine_todo_alias_is_gone_and_the_router_says_the_new_name():
    assert "routine todo" not in raw("modes/routine.md")
    assert "routine todo" not in raw("modes/todo.md")
    sentence = next(s for s in re.split(r"(?<=\.) ", text("SKILL.md")) if "/jsmd routine todo" in s)
    assert "`todo`" in sentence and "`/jsmd todo`" in sentence and "line" in sentence


def test_review_step_7_names_the_step_that_covers_each_adds_cell():
    review = text("modes/review.md")
    step9 = review[review.index("7. Run what the level adds"):review.index("8. Before reporting a check")]
    level2 = step9[step9.index("from level 2"):step9.index("at level 4")]
    level4 = step9[step9.index("at level 4"):step9.index("at level 5")]
    level5 = step9[step9.index("at level 5"):step9.index("re-review")]
    assert "tests the diff touches" in level2 and "covering the changed code" in level2 and "whoever wrote" in level2
    assert "step 4" in level4
    for part in ("twice", "out of order", "concurrently", "rollback step", "disposable copy", "skipped per step 8",
                 "duplicated in other layers or repos", "cost and performance"):
        assert part in level4, part
    assert "full suite" in level5 and "benchmarks" in level5 and "`## panel`" in level5
    assert "`## Re-review`" in step9.split(";")[-1]
    assert "Every check of the chosen level is done" in review and len(raw("modes/review.md").splitlines()) <= 120


def test_grill_challenge_ends_with_next_none():
    last = " ".join(raw("modes/grill.md").rstrip().split("\n\n")[-1].split())
    assert last.startswith("Next:") and "`spec`" in last and "`implement`" in last
    assert re.search(r"`grill challenge`[^;.]*\bnone\b", last), last
    after = text("templates/router-cases.md").split("## After a mode")[1].split("## Four options")[0]
    assert re.search(r"`Next:` gives none for the case that ran.{0,60}inside a condition", after)
    assert ("Before you name a next mode, or route a message that comes after a mode ended in this session, read "
            "`templates/router-cases.md` § After a mode.") in text("SKILL.md")


def test_go_on_start_runs_a_ticket_check_only_after_the_confirmation_of_step_4():
    start = text("modes/go-on.md").split("## start")[1].split("## Loop")[0]
    step2 = start.split(" 2. ")[1].split(" 3. ")[0]
    step5 = start.split(" 5. ")[1].split(" 6. ")[0]
    assert "Run it in `dir` now" not in step2
    ticket = step2[step2.index("from a ticket"):]
    assert "not run" in ticket and "step 5" in ticket, ticket
    assert re.search(r"run each ticket check in its `dir`", step5)
    passes = step5[step5.index("run each ticket check"):step5.index("`go_on.py start")]
    assert "rewrite" in passes and "must fail" in passes and "yes" in passes, passes
    after_start = step5[step5.index("`go_on.py start"):]
    assert "`answer`" in after_start and "rewritten check" in after_start
    no_yes = step5[step5.index("no yes"):step5.index("Write the plan")]
    assert "gives a check" in no_yes and "leaves" in no_yes, no_yes
    step4 = start.split(" 4. ")[1].split(" 5. ")[0]
    assert re.search(r"One confirmation covers it, except[^.]*step 5", step4)


def test_go_on_start_rewrites_a_check_that_passes_before_the_work_never_one_that_fails():
    start = text("modes/go-on.md").split("## start")[1].split("## Loop")[0]
    step2 = start.split(" 2. ")[1].split(" 3. ")[0]
    step5 = start.split(" 5. ")[1].split(" 6. ")[0]
    assert re.search(r"rewrite one that passes\b", step2) and "until it passes" not in step2
    assert re.search(r"passes before the work: rewrite it", step5) and "rewrite one that fails" not in step5
    review = text("templates/go-on-plan-review.md")
    assert re.search(r"rewritten check[^;]*except one from a ticket, which runs only in step 5", review)
    step1 = start.split(" 2. ")[0]
    assert re.search(r"ticket's command first runs in step 5, after step 4's yes", step1)
    assert "each condition is noted in step 5 and gates the dispatch" in step1
    assert step1.index("gates the dispatch") < step1.index("first runs in step 5")


def test_go_on_done_asks_for_the_commit_before_it_runs_check():
    done = text("modes/go-on.md").split("- `done`:")[1].split("- `working`")[0]
    assert re.search(r"\bcommit\b.*`check <run> <attempt>`", done), done


def test_go_on_loop_step_2_tells_a_roles_reply_is_json_and_verdict_is_called_once():
    step2 = text("modes/go-on.md").split("2. Handle worker `STATUS` lines")[1].split(" 3. `go_on.py next")[0]
    assert "Record a reviewer's reply as `templates/go-on-review.md` says, the `roles` mod's JSON reply included" in step2
    assert "Record a reviewer's `VERDICT` reply" not in step2
    review = text("templates/go-on-review.md")
    roles = review[review.index("With the `roles` mod on"):]
    assert roles.index("JSON") < roles.index("`VERDICT`") and "not a `VERDICT`" in roles
    for line in ("`verdict` is called once", "`mods/roles/templates/go-on-reviews.md`"):
        assert line in roles, line


def test_grill_compares_routes_and_recommends_one_before_the_baseline():
    grill = text("modes/grill.md")
    step2 = grill[grill.index("2. Start a decision tree") : grill.index("3. Before asking")]
    for token in ("impediments", "% range", "(inferred)", "source", "spike", "verification harness",
                  "higher chance", "wait for the user"):
        assert token in step2, token
    compare, recommend, baseline = (step2.index(w) for w in ("compare them first", "Recommend exactly one route",
                                                             "parts stay as the baseline"))
    assert compare < step2.index("most uncertain slice") < recommend < baseline
    assert "Ask first whether one bundle fits as the baseline" not in grill
    brainstorm = text("modes/brainstorm.md")
    assert "it recommends nothing" in brainstorm
    assert "do not answer it inside this mode" in brainstorm
    assert "chance of success" not in brainstorm


# Canonical summary (SKILLS-16)

STATUSES = ["merged #N", "open PR #N", "in flight <branch>", "verified uncommitted", "reverted #N", "planned"]
EXEMPT = ("- Tried and failed:", "- Cut:")


def _status_pattern(status):
    return re.escape(status).replace(r"\#N", r"\#[0-9]+").replace(r"\<branch\>", r"\S+")


STATUS = re.compile(r" · (?:" + "|".join(_status_pattern(s) for s in STATUSES) + "|n/a)$")


def _summary_blocks(rel):
    """The fenced blocks of a file whose first non-blank line is `## Objective`."""
    blocks = re.findall(r"^```[a-z]*\n(.*?)^```", raw(rel), re.MULTILINE | re.DOTALL)
    return [b for b in blocks if b.strip().splitlines()[0] == "## Objective"]


def _bullets_with_status(block):
    section, found = None, []
    for line in block.splitlines():
        if line.startswith("## "):
            section = line[3:]
        elif section in ("Facts", "Decisions", "Open") and line.startswith("- "):
            found.append(line)
    return found


def test_summary_template_has_four_sections_and_the_closed_statuses():
    template = re.sub(r"^```.*?^```", "", raw("templates/summary.md"), flags=re.MULTILINE | re.DOTALL)
    assert re.findall(r"^## (.+)$", template, re.MULTILINE) == [
        "Format", "Statuses", "What memory stores", "Example"]
    block = _summary_blocks("templates/summary.md")[0]
    assert re.findall(r"^## (.+)$", block, re.MULTILINE) == ["Objective", "Facts", "Decisions", "Open"]
    assert "Original:" in block and "Tried and failed:" in block
    statuses = text("templates/summary.md").split("## Statuses")[1].split("## What memory stores")[0]
    for status in STATUSES + ["n/a"]:
        assert status in statuses, status


def test_summary_example_pair_has_the_same_shape():
    example = raw("templates/summary.md").split("## Example")[1]
    blocks = re.findall(r"^```[a-z]*\n(.*?)^```", example, re.MULTILINE | re.DOTALL)
    assert len(blocks) == 2 and all(b.strip().splitlines()[0] == "## Objective" for b in blocks)
    headings, statuses = [], []
    for block in blocks:
        headings.append(re.findall(r"^## (.+)$", block, re.MULTILINE))
        assert len(re.findall(r"^Original: ", block, re.MULTILINE)) == 1
        bullets = _bullets_with_status(block)
        tried = [b for b in bullets if b.startswith("- Tried and failed:")]
        assert len(tried) == 1 and bullets[-1] == tried[0]
        checked = [b for b in bullets if not b.startswith(EXEMPT)]
        assert checked and all(STATUS.search(b) for b in checked), checked
        statuses.append([STATUS.search(b).group(0) for b in checked])
    assert headings[0] == headings[1] == ["Objective", "Facts", "Decisions", "Open"]
    assert statuses[0] == statuses[1]


def test_summary_example_lines_differ_only_where_the_inputs_differ():
    example = raw("templates/summary.md").split("## Example")[1]
    inputs = [" ".join(re.sub(r"^> ?", "", b, flags=re.MULTILINE).split())
              for b in re.findall(r"(?:^>.*\n)+", example, re.MULTILINE)]
    blocks = re.findall(r"^```[a-z]*\n(.*?)^```", example, re.MULTILINE | re.DOTALL)
    assert len(inputs) == 2 and len(blocks) == 2
    assert "Each gives its own summary" in example and "Both give this summary" not in example
    tried = [next(b for b in _bullets_with_status(blk) if b.startswith("- Tried and failed:")) for blk in blocks]
    for line, source in zip(tried, inputs):
        assert line.endswith("did not help") and "did not help" in source, line
    objectives = [blk.splitlines()[1] for blk in blocks]
    for obj, source in zip(objectives, inputs):
        assert obj.lower().rstrip(".") in source.lower(), obj
    for blk in blocks:
        decisions = blk.split("## Decisions")[1].split("## Open")[0]
        assert "planned" not in decisions and "n/a" in decisions


def _unreleased_entries():
    """The bullet entries of CHANGELOG.md's Unreleased section and the release after it, whitespace joined: a
    release empties Unreleased, and its lines live on in the release's own section."""
    section = (SKILL.parents[1] / "CHANGELOG.md").read_text(encoding="utf-8").split("## Unreleased")[1]
    section = "\n".join(re.split(r"^## ", section, flags=re.MULTILINE)[:2])
    return [" ".join(e.split()) for e in re.split(r"^- ", section, flags=re.MULTILINE)[1:]]


def test_compact_ends_on_the_canonical_summary():
    compact, source = text("modes/compact.md"), raw("modes/compact.md")
    assert "`templates/summary.md` § Format" in compact
    for old in ("## Continue", "## Keep", "## Dropped", "## Next"):
        assert old not in source, old
    assert "headings below" not in compact
    assert "Omit an empty bullet, except Tried and failed, which says `none`" in compact
    assert "at most 40 lines" in compact and "- Cut:" in compact
    assert "Continue is" not in (SKILL.parents[1] / "evals" / "routing.jsonl").read_text(encoding="utf-8")
    assert any("`compact`" in e and "`templates/summary.md`" in e for e in _unreleased_entries())


def test_memory_records_a_round_as_the_canonical_summary():
    memory = text("modes/memory.md")
    assert "`templates/summary.md` § Format" in memory
    for word in ("Objective", "Facts", "Decisions", "Open"):
        assert word in memory, word
    record = memory[memory.index("record what a round produced"):memory.index("2. Pick the store")]
    assert "§ What memory stores" in record and "` · <status>`" in record and "`PR #N`" in record
    assert re.search(r"status[^.]*never[^.]*`status` field", record), record
    assert re.search(r"`planned`[^.]*not stored", record), record
    source = raw("modes/memory.md")
    for kept in ("depends_on:\n  - <path>@<sha>", "id: <12-char content hash>", "Steps 3 to 10 still apply"):
        assert kept in source, kept
    assert any("`memory`" in e and "`compact`" in e for e in _unreleased_entries())


def test_retro_ends_on_the_canonical_summary():
    retro = text("modes/retro.md")
    last = retro.split("7. Rank")[1]
    assert "`templates/summary.md` § Format" in last
    for word in ("Objective", "Facts", "Decisions", "Open"):
        assert word in last, word
    open_part = last.split("Open,")[1].split(";")[0]
    assert re.search(r"`n/a` for a declined", open_part), open_part
    assert "ends on the round's summary" in retro.split("## Stop when")[1]
    assert any("`retro`" in e and "`memory`" in e and "`compact`" in e for e in _unreleased_entries())


def test_summary_format_lives_only_in_its_template():
    closed = re.compile("`(" + "|".join(re.escape(s) for s in STATUSES + ["n/a"]) + ")`")
    for path in MODE_FILES:
        for line in path.read_text(encoding="utf-8").splitlines():
            assert not re.match(r"^## (Objective|Facts|Decisions|Open)$", line), (path.name, line)
            assert len(set(closed.findall(line))) < 3, (path.name, line)


def test_support_gives_the_todo_add_step_what_it_would_ask():
    """G001: `add` asked for the section, so a support request was never registered."""
    step1 = text_of(raw("modes/support.md"), "1. Register it", "2. Run steps")
    for given in ("section Now", "`from: other-team`", "`next: ", "no optional field", "already in `todo.md`"):
        assert given in step1, given
    # Review of #125: taking a listed request again replaced its next step, its rank in Now, and a running wait.
    kept = " ".join(step1.split())
    assert ("the `todo` mode's `back <id>` when it is waiting, `todo.py move <id> now` only when it is still not in Now, that "
            "`next` only when it has none, then `start`") in kept
    step2 = text_of(raw("modes/support.md"), "2. Run steps 1 to 5 of `modes/brief.md`", "3. When the ask lacks")
    assert "never the end of the reply" in step2
    add = text_of(raw("modes/todo.md"), "## add <text or id>", "## review")
    assert "ask only for what is missing" in add and add.index("ask only for") < add.index("1. Ask which section")


def test_watch_settles_at_start_who_a_red_round_writes_to():
    """G005: `comms` stopped at the missing place and circle, and the draft never came."""
    start = text_of(raw("modes/watch.md"), "## start", "## round")
    assert "`rollback_to`" in start and "`comms.py circle <place>`" in start
    assert "leave the key out when the user decides" in " ".join(start.split())
    red = text_of(raw("modes/watch.md"), "   - red:", "4. On the last planned round")
    for part in ("`rollback_to`", "`--dest-circle`", "show the draft in this reply", "ask the user for the decision here",
                 "ask for the audience and the place"):
        assert part in red, part
    assert "else the one the place gives" in text("modes/comms.md")


def test_metrics_shows_the_printed_clock_and_says_parallel_only_when_it_was():
    """G002 and G041: the mode asked for a conversion it forbids, and called rounding parallel work."""
    metrics = text("modes/metrics.md")
    assert "The clock as `clock` prints it (h:mm)" in metrics and "`days_clock`" in metrics
    assert "`groups_clock`" in metrics and "`groups_clock`" in text("templates/day.md")
    assert "say sessions ran in parallel only when `parallel_minutes` is above zero" in metrics
    assert "When `agent_minutes` is above the clock, show both and say" not in metrics


def test_the_router_and_rule_3_say_how_to_know_a_repo_is_under_deployed():
    router = text("SKILL.md")
    rule3 = router[router.index("3. **Read the ref that runs.**"):router.index("4. **Done means verified.**")]
    assert "`Deployed:` line" in router[:router.index("§ Mods and extensions before you pick a mode")]
    assert ("Before you read anything at another ref (production, a remote branch: its code, configuration, or history), or repeat a claim read "
            "at an older sha, in this session or in a note, ticket, or handoff, read `templates/shared-rules.md` "
            "§ Another ref and follow it.") in rule3
    ref = text("templates/shared-rules.md").split("## Another ref")[1].split("## Write path")[0]
    assert "the `Deployed:` line of `config.py modes`" in ref and "`config.py get deployed.repos`" in ref
    assert "configuration" in rule3


def test_investigate_pins_the_deployed_ref_before_it_reads_configuration():
    """G004: step 6 read the local configuration, and the ref came only in step 7."""
    step6 = text_of(raw("modes/investigate.md"), "6. Read configuration", "7. Check each hypothesis")
    assert "resolve the deployed ref first (shared rule 3)" in step6 and "never the working tree" in step6
    assert "the configuration kept in the repo" in text("modes/support.md")


def test_summary_change_is_recorded_in_changelog_and_refs():
    entries = [e for e in _unreleased_entries()
               if all(n in e for n in ("`templates/summary.md`", "`compact`", "`memory`", "`retro`"))]
    assert len(entries) == 1
    row = next(l for l in (SKILL.parents[1] / "refs" / "REFS.md").read_text(encoding="utf-8").splitlines()
               if l.startswith("| pstack |"))
    assert "compact, memory (canonical summary" in row and row.count("retro (") == 1


def test_the_router_prints_the_command_table_for_a_typed_bare_jsmd_or_help():
    router = text("SKILL.md")
    assert "`/jsmd` alone or `/jsmd help`" in router and "`scripts/config.py commands`" in router
    assert "`$jsmd`" in router and "`/jsmd support <id>`" in router
    assert "Loading the skill yourself with no argument prints nothing" in router
    assert "command table" in router.split("## Files")[1]


def test_go_on_level_check_template_runs_one_cheap_read_only_check_and_routes_drift_by_rule_11():
    template = text("templates/go-on-level-check.md")
    for phrase in ("1 + the highest dependency level among its `after` items", "`plan.json`",
                   "not the `roles` mod's risk level", "The highest dependency level is never checked",
                   "`checked by the user`, or `merged nothing`", "one fresh read-only subagent (`Agent`)",
                   "`dispatch.trivial`", "the cheapest the harness offers", '"on track"|"drift"',
                   "rerun once", "No second checker", "`ask --level <n>` whether to widen or change the scope",
                   "`ask --kind confirmation`", "`note` it on no item", "Change nothing",
                   "merged nothing at <tip per repo>", "while no checker is out and no ask is open on it",
                   "dependency level <n> check started", "checked by the user at <tip per repo>",
                   "that note counts as checked", "The base is the latest tip noted for that repository",
                   "Do not send the final report while one is out", "level-check lost <n>",
                   "means the checker was lost", "ask the same checker again with `SendMessage`",
                   "after a new started note", "like a `checked by the user` note (§ Reply)"):
        assert phrase in template, phrase
    assert [n for n, line in enumerate(raw("templates/go-on-level-check.md").splitlines(), 1) if len(line) > 120] == []


def test_go_on_checks_each_dependency_level_before_the_next():
    body = raw("modes/go-on.md")
    three = text_of(body, "3. `go_on.py next <run>`", "4. `go_on.py next <run>` again")
    five = text_of(body, "5. Test each entry of `conditions`", "6. Fill")
    start5 = text_of(body, "5. Then run each ticket check", "6. With a final check")
    assert ("Once the lowest unchecked dependency level is closed, with no checker out and no ask open on it, and "
            "`next` does not say `stopped`, check it once as `templates/go-on-level-check.md` says") in three
    assert ("as `templates/go-on-level-check.md` § Gate says, and run `next` again after a `condition met` note. Then "
            "take `ready` in order and `dispatch <run> <id>` up to `slots`") in five
    assert "create the run branches and `note` each one's tip" in start5
    assert "each blocker condition on its item as `condition: <line>`" in start5
    assert "A scope finding (rule 11) that blocks an item or a dependency level" in text("templates/go-on-terms.md")
    assert "a level checker's JSON as `templates/go-on-level-check.md` says" in " ".join(body.split())
    assert "A lost level checker: `templates/go-on-level-check.md` § Checker." in " ".join(body.split())
    assert "every lower level" not in text("modes/go-on.md")
    loop = body.split("## Loop")[1].split("## status")[0]
    for n in range(1, 7):
        assert re.search(rf"^{n}\. ", loop, re.M), n
    changelog = " ".join((SKILL.parents[1] / "CHANGELOG.md").read_text(encoding="utf-8").split())
    assert "dependency level" in changelog


def test_the_audit_reads_go_on_files_where_go_on_py_writes_them():
    audit = " ".join(raw("templates/go-on-report.md").split("\n## Audit\n")[1].split())
    layout = (SKILL / "scripts" / "go_on.py").read_text(encoding="utf-8").split('"""')[1]
    assert "`notes.md` in the run's `dir`" in audit and "briefs/notes.md" not in audit
    for path in ("receipts/<attempt>.json", "receipts/final.json", "mutations/<attempt>.json"):
        assert f"`{path}`" in audit, path
        folder, name = path.split("/")
        entry = re.search(rf"^  {folder}/ .*?(?=^  \S|\Z)", layout, re.MULTILINE | re.DOTALL)
        assert entry and name in entry.group(0), path
    assert re.search(r"^  notes.md +the run notes", layout, re.MULTILINE)
    assert "the `verdict` events in `events.jsonl`" in audit and "  events.jsonl" in layout
    reviews = audit.split("REVIEWS:")[1].split("TRANSCRIPT:")[0]
    assert "`reviews/<attempt>.md` when it exists" in reviews and "VERDICT" not in reviews
    assert "RULES: <paths of the project's rule files, or `none`>" in audit
    assert "read under the rule files RULES names" in audit


def test_lead_end_writes_the_final_reports_of_an_earlier_day_in_that_days_ledger():
    """A bare `row set` is refused there, and the refusal says to write nothing and run `end`, which was running."""
    end = text_of(raw("modes/lead.md"), "## end", "## Stop")
    assert "with `lead.py --day <date> row set` when the day you close is an earlier one" in end
    assert "write to neither ledger, but for the `end` of that day" in text("templates/lead.md")
    assert "After the answer, and on a yes after that `end`, today's ledger is the one to write" in text("templates/lead.md")


def test_run_report_audit_is_one_fresh_read_only_pass_with_a_closing_line():
    report = text("templates/go-on-report.md")
    audit = " ".join(raw("templates/go-on-report.md").split("\n## Audit\n")[1].split())
    assert "`transcript: unavailable: <reason>`" in report.split("## Audit")[0]
    # both claimed the last line of the report: the arms put the skipped checks after the audit
    assert "Then the checks you skipped, unless `focus` put them before the result (shared rule 9)." in report
    # nothing goes after the closing block, and a stopped run also asks something: the question has a place above it
    assert "with the question the mode orders with this report (resume, close the run)" in report
    assert "and new ones go here as a question" in report  # beside the check it asks about
    go = text("mods/roles/templates/orchestrate-go.md")
    assert "after a `stop`, the draft asks whether to close it" in go
    assert "at its end (above the audit that closes a run's report), or with `focus` on, before" in text("SKILL.md")
    for part in (
            "Run it once for each report you send, right before sending it: in `go-on`, Loop step 4's `finished` "
            "branch and `stop`'s report (a `budget`, `breaker`, or `stopped` stop sends `stop`'s report); in "
            "`orchestrate go`, step 5's report, before any `go close`. A resumed run is audited again at its next "
            "report, over its whole trail.",
            "The auditor is new: not you, and not a worker or reviewer of this run.",
            "never a fork",
            "Before starting it, check that it can read the five inputs and can write nothing: a subagent type with "
            "no edit or write tool (in Claude Code, `Explore`) whose brief forbids any mutating command, or a "
            "sandbox mounted read-only (Codex `--sandbox read-only`). When the harness offers neither, start no "
            "auditor; the audit failed, reason no read-only auditor.",
            "When the harness offers another model, use it",
            "another provider only when the project's rules on sending code allow it",
            "never one guessed by name or date",
            "Write `unavailable: <reason>`",
            "An action a note or report claims (a push, a pull request, a merge, a check, a `done`) with no receipt, "
            "delivery entry, or transcript line for it is weak evidence.",
            "With TRANSCRIPT unavailable, put in `weak_evidence` every note and REPORT claim that no receipt or review "
            "backs, with the evidence `transcript unavailable`.",
            "A reply outside that shape is rerun once.",
            "A second reply outside it, or an audit that cannot run, ends the report with `Audit failed (<reason>): "
            "this report was not reviewed and is incomplete.` in place of a closing block: never `no flags`, and "
            "never reviewed by a model that did not review it.",
            "When TRANSCRIPT was unavailable, the line `transcript: unavailable: <reason>` goes right above the "
            "closing block.",
            "`Attention (reviewed by <model>)` followed by every entry as given, grouped by list, when any list has "
            "one; `no flags` when all three are empty",
            "Drop no entry and settle no risky choice for the user.",
            "The reply changes no run state: no `fail`, `reopen`, `merged`, `dispatch`, `go result`, `go close`, "
            "merge, or push comes from it, and a flagged item stays as the run left it.",
            "The closing block ends the report, with nothing after it: no offer, no next step.",
            "`<model>` is the name of the model that ran it, never \"an auditor\" or a subagent type: the one you asked "
            "for, else your own.",
            "TRANSCRIPT: <first record your own session's with `go_on.py transcript <run>` or `roles.py go transcript "
            "--run <id>` (a path already recorded is kept once)",
            "Then take the `transcripts` paths whose `exists` is true, oldest first, from `go_on.py status <run>`",
            "a resumed run lists every session that managed it.",
            "a resumed run lists every session that managed it. Pass every usable one.",
            "Write `unavailable: <reason>` only when none is usable"):
        assert part in audit, part
    for part in ("`receipts/<attempt>.json`", "`receipts/final.json`", "notes.md`", "decisions.md`", "`pipeline.json`",
                 "build.json`", "delivery.json`", "-findings.md`", "-review-panel.md`", "`events.jsonl`",
                 "NOTES", "RECEIPTS", "REVIEWS", "TRANSCRIPT", "`weak_evidence`", "`said_not_seen`",
                 "`risky_choice`"):
        assert part in audit, part
    assert "newest" not in report
    assert "the closing block from `## Audit`" in report
    go = text("modes/go-on.md")
    finished = go.split("- `finished`:")[1].split("- `budget`, `breaker`, `stopped`:")[0]
    stop = go.split("## stop")[1].split("## Stop when")[0]
    for part in (finished, stop):
        assert "`templates/go-on-report.md` § Audit" in part
    assert "(see `stop`)" in go.split("- `budget`, `breaker`, `stopped`:")[1]
    steps = " ".join(raw("mods/roles/templates/orchestrate-go.md").split("## Steps")[1].split())
    five = steps.split("5. ")[1].split("6. ")[0]
    assert "Run this skill's `templates/go-on-report.md` § Audit" in five
    assert five.index("draft the report") < five.index("§ Audit") < five.index("then send it")
    assert "ending with that section's closing block or failure line" in five
    for rel in ("mods/roles/templates/orchestrate-go.md", "mods/roles/modes/orchestrate.md"):
        assert "weak_evidence" not in text(rel), rel


def test_tickets_split_to_leaves_by_the_leaf_test():
    step3 = text_of(raw("modes/tickets.md"), "3. Test each proposed ticket", "4. Draft numbered tickets")
    assert "one session builds it, one `Check:` command decides it, and no design choice is left" in step3
    assert "at most 3 paths in `Touches`" in step3 and "into children until each passes" in step3
    assert "A change whose tickets all pass the leaf test stays a flat list." in step3
    assert "lists each child under `Blocked by`, and each child names it in `Parent:`" in step3
    assert "with its own `Check:`" in step3
    # a parent with nothing of its own to commit is no ticket: its children are top-level, grouped under a heading
    assert "nothing of its own to commit is no ticket" in step3
    assert "its children write `Parent: none` and show grouped under a heading in step 9's list" in step3


def test_tickets_leaves_carry_model_effort_and_check():
    tickets = raw("modes/tickets.md")
    step4 = text_of(tickets, "4. Draft numbered tickets", "5. Write acceptance criteria")
    assert "fill `Model:` and `Effort:` as `dispatch.<class>` names them" in step4
    assert "the cheapest the leaf test supports" in step4 and "Any other ticket writes `none`" in step4
    step9 = text_of(tickets, "9. Show the numbered list", "10. After approval")
    assert "indented as a tree" in step9
    assert "List each leaf missing `Model:`, `Effort:`, or `Check:` as incomplete" in step9
    assert "If the list is long for the size of the change, say so and propose merging tickets." in step9


def test_tickets_tree_runs_bottom_up_in_go_on():
    tickets = raw("modes/tickets.md")
    step7 = text_of(tickets, "7. Add blocking edges", "8. Order the list")
    assert "between leaves too" in step7
    step11 = text_of(tickets, "11. Treat a ticket as ready", "## Stop when")
    assert "A tree runs with `go-on start` on the tickets folder" in step11
    assert ("leaves whose blockers are merged run in parallel once the level below them is checked "
            "(`templates/go-on-level-check.md` § Gate), and each parent after its children") in step11


def test_go_on_shows_a_ticket_suggestion_and_moves_up_only_for_a_reason():
    go_on = raw("modes/go-on.md")
    step2 = text_of(go_on, "2. Draft one row per item", "3. Always have one fresh")
    assert "A ticket's `suggestions` entry is shown beside them in step 4's table" in step2
    assert "enters the row only when the user picks it" in step2
    setup3 = text_of(go_on, "3. Read `scripts/config.py get go_on`", "4. End the turn")
    assert "`templates/go-on-terms.md` § Workers" in setup3
    workers = " ".join(raw("templates/go-on-terms.md").split("## Workers")[1].split("## Plan terms")[0].split())
    assert "the attempt's model and effort" in workers and "`dispatch --model`" in workers
    assert "a retry as `templates/go-on-terms.md` § Retries says" in text_of(go_on, "5. Test each entry of `conditions`", "6. Fill")
    loop5 = " ".join(raw("templates/go-on-terms.md").split("## Retries")[1].split("## What reaches")[0].split())
    assert "Move a retry to a costlier model with `dispatch --model --effort` only when the user asks" in loop5
    assert "after two failed attempts on the row's model" in loop5
    assert "name which reason in `--change`; with neither, keep the row's" in loop5
    terms = text("templates/go-on-terms.md")
    assert "propose `attempts` 3" in terms and "a ticket's suggested model below its `dispatch.<class>` entry" in terms
    report = text("templates/go-on-report.md")
    assert "the model it ran on (its last brief's `MODEL` line" in report
    assert "and an offer to rerun it on a costlier one" in report
    rules = text("mods/roles/rules.md")
    model = rules[rules.index("**Model and effort.**"):rules.index("**Worker briefs stay as they are.**")]
    assert "A ticket's `suggestions` entry is shown beside them; the user picks." in model


def test_implement_shows_the_ticket_suggestion_and_moves_up_only_for_a_reason():
    step2 = text_of(raw("modes/implement.md"), "2. Say", "3. Check")
    assert ("When it prints an entry, or the ticket has `Model:` or `Effort:`, follow `templates/implement-cases.md` "
            "§ Model.") in step2
    model = text("templates/implement-cases.md").split("## Model")[1].split("## ")[0]
    assert "Show the ticket's `Model:` and `Effort:` beside it, when it has them; they never replace it on their own." in model
    assert "Recommend a costlier model only when the user asks, or after two runs on the chosen model failed" in step2
    assert "say which reason applied" in step2 and "With neither, keep the chosen one." in step2
    assert "The user's answer wins over the setting." in step2


def test_pstack_row_names_the_escalation_rule():
    row = next(line for line in (REPO / "refs" / "REFS.md").read_text(encoding="utf-8").splitlines()
               if line.startswith("| pstack |"))
    assert "go-on (move to a costlier model" in row and "implement (the same rule)" in row


def test_a_drift_never_writes_on_track_and_a_blocking_one_is_checked_on_the_answer():
    after = " ".join(raw("templates/go-on-level-check.md").split("## After")[1].split())
    assert after.count("on track at") == 1  # only the `on track` reply writes it
    assert 'With no `blocking` entry: `note <run> --text "dependency level <n> drift noted at <tip per repo>"`' in after
    assert ("With one: no result note while its ask is open; on the user's answer, `note <run> --text "
            '"dependency level <n> checked by the user at <tip per repo>"`') in after
    head = " ".join(raw("templates/go-on-level-check.md").split("\n\n")[1].split())
    assert head.startswith("Used by `modes/go-on.md` `start` step 5, Loop steps 2 to 5, and `resume` step 2.")


def test_the_go_on_audit_gets_each_item_state():
    notes = " ".join(raw("templates/go-on-report.md").split("NOTES:")[1].split("RECEIPTS:")[0].split())
    assert notes.startswith("<go-on: the `items` of `go_on.py status <run>`, each with its `state` and `notes`")


def test_tickets_fills_model_and_effort_without_dispatch_as_lead_does():
    step4 = " ".join(raw("modes/tickets.md").split("4. Draft")[1].split("5. Write")[0].split())
    assert ("without `dispatch`, a model id and an effort level you recommend, and offer to fill `dispatch`"
            in step4)


def test_go_on_gate_holds_a_deploy_condition_and_a_held_item_takes_no_slot():
    gate = " ".join(raw("templates/go-on-level-check.md").split("## Gate")[1].split("## Checker")[0].split())
    assert ("`go_on.py` holds an item `waiting`, out of `ready`, while a lower dependency level has no result note on "
            "no item") in gate
    assert "holds every item while an `ask --level` is open" in gate
    assert "`next` lists it under `conditions` once nothing else holds it" in gate
    reply = " ".join(raw("templates/go-on-level-check.md").split("## Reply")[1].split("## After")[0].split())
    assert "again: `ask --level <n>` the user, naming the dependency level" in reply
    assert "A `related` confirmation holds no dispatch, only the run's end." in gate
    assert "until the user says it is met: then the `condition met` note" in gate
    assert "with no `condition met: <line>` note for that same line" in gate
    assert "test each of its `lines` with a read-only command" in gate
    assert 'note <run> --item <id> --text "condition met: <line>"' in gate
    # not met: one ask, never a silent wait, never a second ask after "wait"
    assert "and the line is not under `asked`: `ask --item <id>` once" in gate
    assert "when its blocker is an item of this run, that the run never deploys it" in gate
    assert 'on wait, `note <run> --item <id> --text "condition wait: <line>"`, ask no more on it' in gate
    assert "test it again at each check-in" in gate and "on skip, `skip <run> <id>`" in gate
    assert "Loop step 5 tests the `conditions`" in gate and "`conditions`" in text("modes/go-on.md").split("## Loop")[1]


def test_go_on_stop_waits_for_a_level_checker_before_push_or_report():
    body = raw("modes/go-on.md")
    four = " ".join(text_of(body, "4. `go_on.py next <run>` again", "5. Test each entry").split())
    wait = "On `stop`, once no level checker is out:"
    assert wait in four and four.index(wait) < four.index("push each run branch")
    assert "a level's ask is open" not in four  # `next` already holds final and finished on open asks
    stop = " ".join(body.split("## stop")[1].split("## Stop when")[0].split())
    assert "starting no level checker; wait for one that is out, unless the user will not wait" in stop
    assert stop.index("wait for one that is out") < stop.index("send the report")


def test_the_audit_reads_the_drafted_report():
    audit = " ".join(raw("templates/go-on-report.md").split("\n## Audit\n")[1].split())
    assert ("Draft the report first, without its closing block (in `go-on`, items 1 to 6): the auditor reads that "
            "draft as REPORT") in audit
    assert "REPORT: <the drafted report without its closing block: go-on, items 1 to 6; orchestrate go, step 5's report>" in audit
    assert "Check each note, and each claim of REPORT" in audit and "four inputs" not in audit
    assert "every note and REPORT claim that no receipt or review backs" in audit
    assert "a note or REPORT claim the trail does not back" in audit and "a check a note or REPORT says was run" in audit
    go = " ".join(raw("mods/roles/templates/orchestrate-go.md").split())
    assert go.index("draft the report: per item") < go.index("§ Audit over the run's items and that draft")


def test_go_on_names_its_worktrees_when_worktree_use_is_never():
    terms = " ".join(raw("templates/go-on-terms.md").split())
    assert "with `git.worktree.use` set to `never`, say that the run still makes worktrees: one per repo on `go-on/<run>/run`" in terms
    assert "for `subagent` workers, or where `lead`'s settings put it for `session` workers" in terms
    step4 = " ".join(text_of(raw("modes/go-on.md"), "4. Show in one message", "5. Then run each").split())
    assert "the integrated check, and worktrees: `templates/go-on-terms.md` § Plan terms" in step4
    schema = (SKILL / "config.schema.json").read_text(encoding="utf-8")
    assert "`go-on` still makes worktrees (its run branch's and its workers')" in schema


def test_an_answered_level_ask_is_noted_at_once_and_never_read_as_a_lost_checker():
    loop1 = " ".join(text_of(raw("modes/go-on.md"), "1. Record what a reply brings first", "2. Handle worker").split())
    assert ("a dependency level's ask: `answer`, then its note as `templates/go-on-level-check.md` § Reply and § After "
            "say, in the same step") in loop1
    level = " ".join(raw("templates/go-on-level-check.md").split())
    assert "no result note, and no ask on that level, open or answered (§ Reply, § After), means the checker was lost" in level
    assert "An answered ask on a level with no result note yet: write that note now, before anything else." in level


def test_a_related_confirmation_left_open_is_asked_again_when_it_holds_the_end():
    after = " ".join(raw("templates/go-on-level-check.md").split("## After")[1].split())
    assert ("`next` holds the final check while it is open: once it is all that is left, ask it again, saying that "
            "the run's end waits on it") in after


def test_the_rerun_offer_names_a_path_go_on_py_allows():
    report = " ".join(raw("templates/go-on-report.md").split())
    assert ("an offer to rerun it on a costlier one in a new `go-on start` holding only that item (`dispatch` refuses "
            "a `failed` item)") in report
    retries = " ".join(raw("templates/go-on-terms.md").split("## Retries")[1].split("## What")[0].split())
    assert "after two failed attempts on the row's model (so only with `attempts` 3 or more, § Plan terms)" in retries


def test_tickets_rates_a_class_before_reading_dispatch_and_go_on_notes_tips_in_one_shape():
    step4 = " ".join(raw("modes/tickets.md").split("4. Draft")[1].split("5. Write")[0].split())
    assert "as `dispatch.<class>` names them, the class rated as `implement` step 1 rates it" in step4
    start5 = " ".join(text_of(raw("modes/go-on.md"), "5. Then run each ticket check", "6. With a final check").split())
    assert "`note` each one's tip (`run branch <repo> at <sha>`)" in start5


def test_review_panel_runs_a_context_reviewer_only_with_an_item():
    panel = text("templates/review-panel.md")
    for part in ("| `context` | Does the change do what the plan and the decisions say? |",
                 "with none named, all six when run alone or by the roles mod", "`no item: context reviewer not run`", "(a ticket link alone is no item)",
                 "Only `context` gets a CONTEXT line; the other roles get none.",
                 "CONTEXT: <paths of the item's plan, decisions, and notes; only for the `context` role>",
                 "each finding also tagged `fresh`, `context`, or `both`, by which kind of role raised it",
                 "each started fresh, one of them also given the item's context"):
        assert part in panel, part
    assert "else all five" not in panel and "each with fresh context" not in panel
    assert "product, and one with the item's context)" in text("SKILL.md")
    readme = text("../../README.md")
    assert "and with an item one more reviewer with its context; refuters attack each finding" in readme
    assert ("the review stage running a reviewer with no context and one with the plan, decisions, and notes,"
            in readme)
    assert "reviewers in roles, one given the item's context" in text("templates/review-depth.md")


def test_a_criterion_changed_at_a_gate_reaches_both_reviewers():
    role_vars = text("mods/roles/templates/role-vars.md")
    assert ("When the user adds, changes, or drops an acceptance criterion at a gate, write the whole list as it now "
            "stands to `stages/criteria.md`") in role_vars
    assert "its list replaces the request's criteria" in role_vars
    for prompt in ("reviewer", "context_reviewer"):
        body = text(f"mods/roles/prompts/{prompt}.md")
        assert "acceptance criteria (`stages/criteria.md` instead when your sources list it)" in body, prompt


def router_row(rel, mode):
    rows = [line for line in raw(rel).splitlines() if line.startswith(f"| `{mode}` |")]
    assert len(rows) == 1
    return rows[0].split(" | ")[1]


def test_router_routes_the_call_by_the_call_line():
    router = text("SKILL.md")
    for phrase in ("A message that opens with the name in `lead.call` (settings) or the name the session announced, "
                   "in any case, and a comma or colon is the user naming a mode: read `templates/router-cases.md` "
                   "§ Call for which one, before you start it.",):
        assert phrase in router, phrase
    call = text("templates/router-cases.md").split("## Call")[1].split("## After a mode")[0]
    for phrase in ("the mode the `Call:` line of `config.py modes` gives", "with no `Call:` line", "names `lead`.",
                   "the never-unasked tier does not hold it back",
                   "When the `Call:` line names `orchestrate` or `orchestrate auto`, first run", "roles.py check",
                   "the role map failed its check", "`/jsmd lead`"):
        assert phrase in call, phrase
    assert "and a comma or colon names `lead`." not in router, "the call no longer always names lead"
    assert router_row("SKILL.md", "routine").startswith("Plan or end the day yourself, with no agent sessions")
    lead = router_row("SKILL.md", "lead")
    assert lead.startswith("Open the day with agent sessions you follow, one per task")
    assert "the `lead.call` name opens it unless the `Call:` line names another mode" in lead
    assert "orchestrate" not in lead and "orchestrate" not in router_row("SKILL.md", "routine")
    roles = router_row("mods/roles/modes.md", "orchestrate")
    assert roles.startswith("Open the day and take each item to delivery in one chat")
    assert "`lead.call` name opens it while this mod is on" in roles


def test_mode_files_say_where_the_call_goes():
    assert "when the router's `Call:` line names `lead`, or the role map fails its check" in text("modes/lead.md")
    assert "The `lead.call` name opens the day here" in text("mods/roles/modes/orchestrate.md")
    readme = " ".join((REPO / "README.md").read_text(encoding="utf-8").split())
    assert "`orchestrate`, or `orchestrate auto` by `call_mode`" in readme


def test_skill_md_defines_the_roles_mod_and_keeps_the_main_chain_orchestrate():
    skill = text("SKILL.md")
    assert "for an `orchestrate` row, read its § Roles mod too" in skill
    cases = text("templates/router-cases.md")
    assert "The main chain is `grill → spec → tickets → implement → pr → watch → validate → retro`;" in cases
    rule = cases[cases.index("The roles mod is on when"):]
    for part in ("`config.py modes`", "`mods/roles/modes/orchestrate.md`", "`roles.py check`", "`orchestrate go`",
                 "`orchestrate <item>`", "work as if the mod were off"):
        assert part in rule[:900], part


def test_tickets_next_names_implement_and_orchestrate_go_with_the_roles_mod():
    last = " ".join(raw("modes/tickets.md").rstrip().split("\n\n")[-1].split())
    assert last.startswith("Next: `implement`") and "roles mod" in last and "`orchestrate go`" in last


def test_backlog_pick_names_orchestrate_go_beside_implement():
    pick = text_of(raw("modes/backlog.md"), "## pick", "## done")
    assert "The work is then `implement`'s." in pick
    assert "`orchestrate go <run id>`" in pick and "roles mod" in pick
    assert "`<run id>` being what `roles.py run-id <id> --repo <repository root>` prints" in pick


def overview_wait_step():
    body = raw("modes/overview.md")
    return text_of(body, "7. ", "## Stop when") + " " + text("mods/roles/templates/overview.md")


def test_overview_lists_open_go_on_asks_with_kind_item_and_run():
    step = overview_wait_step()
    for part in ("`scripts/go_on.py list`", "`go_on.py status <run>`", "`error`", "`finished`", "`final`", "`asks`",
                 "`kind` (question or confirmation)", "the run name as the box",
                 "An ask whose `item` is null belongs to the run: the item cell is the run name",
                 "Never list `answered`"):
        assert part in step, part


def test_overview_lists_roles_asks_and_user_gates_read_only():
    step = overview_wait_step()
    for part in ("`mods/roles/scripts/roles.py go show`", "whose `answer` is null", "box `<run id> · <box>`",
                 "`roles.py status <item> --read-only`", "`parked`", "`started: false`", "`taskdocs.py where <item> --read-only`",
                 "when its `dir` is not null, ask again with `--dir <that dir>`", "(the run id when null)", "`who` is `user`", "`gate after <after>`", "box `<run id>`",
                 "on that ask's line, and a parked item its gate or pause on the park's line, never a second line of "
                 "its own", "`waiting` is not an entry", "the roles mod is on"):
        assert part in step, part
    pitfalls = text_of(raw("modes/overview.md"), "## Pitfalls", "Next: none.")
    assert "only with `--read-only`" in pitfalls and "Never answer, pass, resume, or close" in pitfalls


def test_overview_shows_no_heading_when_nothing_waits_and_names_an_unreadable_source():
    step = overview_wait_step()
    assert "with no entry, no heading and nothing else" in step
    assert "`<command>: <first line of its error>`" in step and "the table stays as it is" in step
    assert "and the list of what waits on them, when it has entries" in text("modes/overview.md")


def test_overview_keeps_its_table_steps():
    body = raw("modes/overview.md")
    kept = body[body.index("## Steps\n"):body.index("\n7. ")]
    assert kept == """## Steps

1. Read the settings with `scripts/config.py get routine`. If they are missing, say that `/jsmd routine` sets them
   up, and stop. `routine.overview` holds the columns, sections, mark, and `due_soon`; each one missing takes
   its default.
2. Read `todo.md` in the routine directory for its tracker ids, then each tracker item's live fields: due date,
   plus title and any other column the settings ask for that the tracker owns (`## The tracker rule` in
   `modes/todo.md`). Local items take their fields from `todo.md`.
3. Run `scripts/todo.py overview --due <id>=<YYYY-MM-DD> ...`, one `--due` per tracker item that has a due date.
   - Keep its row order; never sort, filter, or judge `action` yourself.
   - When it prints `refused:`, relay the reason and stop.
4. Show one table, one row per `rows` entry.
   - Columns: `routine.overview.columns`, else ID, State, Next step, Due, Action. Headers in the reply language.
   - ID: the id, linked to `url` when the row has one. When `name` is not a column, follow it with the name cut
     to about 30 characters (the tracker's title, or the `name` field for a local item).
   - State: `active`, `idle`, `waiting <by> · <workdays> working days`, or `blocked: <note>`, in the reply
     language.
   - Next step: the row's `next`.
   - Due: the date in the user's format, then `(late)` when `late`, else `(<due_workdays> days)` when it is 5 or
     less; `—` without a due date.
   - Action: `routine.overview.action_mark` (default `✓`) when `action` is true, else `—`.
   - Section: the row's `section` (now, next, waiting, later), in the reply language.
   - Other columns as the Fields table in `templates/todo.md` says. An empty cell is `—`.
5. Below the table, one line from `count`: how many need the user out of how many, and how many are late.
6. When the output has `done_but_listed`, name those items in one line: they are done but still in `todo.md`."""


def test_orchestrate_auto_holds_step_1_to_its_own_run_and_asks_in_the_reply():
    auto = text("mods/roles/templates/orchestrate-auto.md")
    for part in ("and under `auto` only: with its `stop` set, step 9 first; else its free items (step 4) go on with "
                 "`next`, with `go resume` when `waiting` and one is free; an item with an open ask waits for its answer",
                 "the question goes in the reply, with no `go ask` (no run is held)",
                 "Each question once a run is held (not step 1's, nor step 2's table)"):
        assert part in auto, part
    row = next(line for line in raw("mods/roles/modes/orchestrate.md").splitlines() if line.startswith("| `go` |"))
    assert "A level 1-2 item has no alignment page, so its push and PR each wait for their own yes" in row
    assert ("Under `auto` with `alignment_covers_pr` on, the yes to the day table covers a light item's (no alignment "
            "gate and no `ship` stage; levels 1-2 in the shipped map) push and PR to the targets its row showed") in row and "off, each waits for its own yes" in row


def test_orchestrate_auto_ids_repository_items_and_opens_no_empty_run():
    two = auto_step(2)
    assert "No item left to run (every one left out or sent to refine): open no run" in two
    assert ("For each item the yes dropped, `go ask <item> --box plan --text <its row>` and `go answer <n> --text "
            "no`, so step 3 leaves it out for this run.") in two
    three = auto_step(3)
    assert ("a repository `TODO.md` item runs under the id `roles.py run-id <its id> --repo <repository root>` "
            "prints (a linked worktree of it gives the same id, as `config.py backlog` gives the same file), in every `roles.py` call and box, so two checkouts never share a state") in three
    assert "A routine item whose link, ticket, or tracker key names a repository item" in three
    assert "`go ask <item> --box plan` (the item need not be in the run yet)" in three


def test_orchestrate_go_records_its_questions_and_overview_reads_finished_items_gates():
    go = text("mods/roles/templates/orchestrate-go.md")
    assert ("each question in it as `go ask <item> --box <plan before build, else review> --text <question> "
            "--run <id>`; its answer with `go answer <n> --text <reply> --run <id>`, then `go resume`") in go
    overview = text("mods/roles/templates/overview.md")
    assert "for each item of the run whose `results` entry is absent or `ok`, `parked` ones included" in overview


def test_orchestrate_auto_refusing_a_longer_run_stops_it_without_a_check_in():
    nine = auto_step(9)
    assert ("on a no, `## stop`, which leaves the run open with no check-in until the user asks for `auto` again"
            in nine)
    assert "with step 4's wait rule in place of the table's `go wait`" in auto_step(8)


def test_orchestrate_auto_closes_past_refine_asks_and_overview_lists_pauses():
    assert ('an open refine ask about an item not in the run does not count, and is answered `go answer <n> --text '
            '"left for a later day"` only just before that `go close`, never while the run stays open.') in auto_step(11)
    nine = auto_step(9)
    assert "unless `go show` already holds an open ask with no item, and wait as step 4 says" in nine
    assert "On the reply, answer every open ask with no item; on a yes, `go extend --run <id>`" in nine
    assert "Each item in the run's `parked` is one entry: the item, `parked: <its reason>`, box `<run id> · review`." in (
        text("mods/roles/templates/overview.md"))
    readme = " ".join(Path(__file__).resolve().parent.parent.joinpath("README.md").read_text(encoding="utf-8").split())
    assert ("with `alignment_covers_pr` on, pushing a light item (no alignment gate and no `ship` stage: levels 1-2 "
            "in the shipped map)") in readme
    overview = text("mods/roles/templates/overview.md")
    assert ("when it is `stopped` with `class` `auth` or `limit`, one entry: the item, `<class> pause at <stage>`, box "
            "`<run id>`") in overview


def test_team_asks_what_it_held_for_refine_before_a_relevel_that_drops_refine():
    team = " ".join(text("mods/roles/templates/team.md").split())
    for part in ("Before a `relevel` to a level without `refine`, ask each held one `stages/decisions.md` does not "
                 "settle, at once as above.", "`roles.py gate <item> <after> --by user --who <its who>`"):
        assert part in team, part


def test_team_sends_every_gate_after_refine_to_its_template():
    team = " ".join(text("mods/roles/templates/team.md").split())
    assert "Every gate after `refine`: follow `templates/refine.md` (this mod's folder) instead." in team
    assert "is instead held back for refine's stop: append it to `stages/notes.md` as held for refine." in team
    refine = " ".join(text("mods/roles/templates/refine.md").split())
    for part in ("runs this at every gate `next` names after `refine`, a resumed item's too",
                 "then `roles.py gate <item> refine --by refine`", "Else ask the user once, numbered",
                 "never reopen refine on your own", "unless the profile's `stops` took it out",
                 "Never drop an item without the user's word, whatever the readiness.",
                 "`roles.py reopen <item> plan` first, so the plan runs again after this gate"):
        assert part in refine, part


def test_team_competing_plans():
    pointer = "For `candidates: n` at start or a `plan` with a `phase` in `next`, follow `templates/plan-candidates.md`"
    assert pointer in text(TEAM_MD)
    template = text("mods/roles/templates/plan-candidates.md")
    for phrase in ("--candidates n", "opening lines", "same_model", "one authorized model for all",
                   "--gen G --sources", "one fresh rubric writer", "start all listed planners together",
                   "brief plan --candidate I", "one fresh judge", "Never reuse a planner's session",
                   "blocking findings", "compete/<n>-g<G>/findings.md", "private to the conductor",
                   "Never copy competition paths, criterion text or candidate content", "only the divergence line",
                   "reopen ITEM scope", "only the merged plan's questions", "stages/<n>-plan-plan.json"):
        assert phrase in template


def test_focus_puts_the_skipped_checks_before_the_result():
    """G012: focus ends on the result and rule 9 ends on the checks skipped; both held, and the reply ended on caveats."""
    step2 = " ".join(text_of(raw("modes/focus.md"), "2. Start with the answer", "3. For multi-step work").split())
    assert "Asked for a count, a list, or a lookup, write that and stop" in step2
    assert "goes before the answer or inside it" in step2 and "never after it" in step2
    for before in ("(a check skipped, ", "how you counted", "that the style is on"):
        assert before in step2, before
    rule9 = text("SKILL.md").split("9. **Say what you did not check.**")[1].split("10. **Owners")[0]
    assert "at its end (above the audit that closes a run's report), or with `focus` on, before the result" in rule9
    assert "whatever order a mode's own report gives" in rule9  # review of #126: security-review ended on them
    assert "A count, a list, or a lookup names one only when it could change the answer" in rule9
    rule3 = text("SKILL.md").split("3. **Read the ref that runs.**")[1].split("4. **Done means verified.**")[0]
    assert "when it could also mean production, say the answer comes from the working tree" in rule3
    assert "for production, \"At `origin/main@abc123`, 3 pending: ...\"" in step2
    assert "and what step 2 puts before the answer come before it" in text("modes/focus.md")
    assert "with `focus` on, before the result" in text("modes/lean.md")
    assert "with `focus` on, the checks go above the lists" in text("modes/minutes.md")


def test_implement_revise_drafts_a_reply_for_an_item_with_no_action_too():
    """G013 and G084: the bot's comment got no reply, and the AI line sat two templates away."""
    drafts = text_of(raw("templates/implement-revise.md"), "## Drafts", "## Push")
    assert "a `no action` item and a bot's comment included" in drafts
    assert "3. Count on a single line, with no list under it (`Not listed: 1 resolved thread, 2 outdated threads`)" in text(
        "templates/implement-revise.md")
    assert "`Written by an AI agent.` in English" in drafts
    fix = text_of(raw("templates/implement-revise.md"), "## Fix", "## Verify")
    assert "With no item to fix, go to § Drafts; there is nothing to push" in fix
    assert "the push is done, declined, or not needed" in text("modes/implement.md")


def test_implement_says_it_skips_the_touches_comparison_without_opening_the_template():
    """G025: the line that says to say so sat in a template a run with no ticket never opened."""
    step7 = text_of(raw("modes/implement.md"), "7. For a single ticket", "8. Write the commit")
    assert "7. For a single ticket, or an item with none (a request, a `go-on` row that names no ticket):" in step7
    assert "With a ticket, claim it as `templates/implement-ticket.md` § Claim says." in step7
    ticket = raw("templates/implement-ticket.md")
    claim = text_of(ticket, "## Claim", "## Touches comparison")
    assert "The tracker write waits for the user's yes (shared rule 7); the ticket file does not." in claim
    assert "or set `Status: in progress` in its file" in claim and "`taken: <branch>`" in claim
    worker = text_of(ticket, "## Worker", "## Claim")
    assert "With no ticket, the report's `done` says the `Touches` comparison was skipped" in worker
    assert "With no ticket, or none of its `Touches`, skip it and say so." in step7
    assert "skip it and say so" not in text("templates/implement-ticket.md")


def test_go_on_confirmations_follow_the_comms_section_for_subagents():
    """G026: a shortened sentence told the agent to say the section's title."""
    terms = text("templates/go-on-terms.md")
    assert 'Say "Through subagents"' not in terms
    for body in (terms, text("modes/lead.md")):  # comms has its own reply shape: {output, receipt}
        assert 'A message goes through "Through subagents" in `modes/comms.md` instead' in body


def test_a_mode_that_starts_by_itself_is_announced_with_its_verb():
    """G058: `todo` was announced without `stop`."""
    assert "Say in one line the command you took it as, verb and arguments included (`/jsmd todo stop T-001`" in text(
        "SKILL.md")
    assert "says in one line the command it took it as, verb and arguments included" in raw("config.schema.json")


def test_the_router_lists_no_script_a_mode_already_names():
    """G007: 2,900 characters of script inventory loaded at every start; each mode names the scripts it runs."""
    files = text("SKILL.md").split("## Files")[1]
    for script in ("aimem.py", "todo.py", "lead.py", "deployed.py", "go_on.py", "watch.py", "comms.py", "drift.py"):
        assert script not in files, script
    for named in ("`scripts/config.py`", "`mods/<name>/`", "`config.schema.json`", "--help"):
        assert named in files, named


def test_the_go_on_reviewer_protocol_loads_only_in_go_on():
    """G027: with the roles mod on, every mode loaded the protocol of go-on's reviewers."""
    rules = text("mods/roles/rules.md")
    assert "`mods/roles/templates/go-on-reviews.md`" in rules and "scope_check" not in rules
    assert "Before `go-on start` step 4 and Loop steps 1 to 3, after a resume or a compaction too, read" in rules
    assert "`mods/roles/templates/go-on-reviews.md`" in text("templates/go-on-review.md")
    for body in (rules, text("mods/roles/templates/go-on-reviews.md")):  # a mod's paths resolve in its own folder
        for name in re.findall(r"`templates/[\w-]+\.md`(?! \(the skill's folder\))", body):
            assert (SKILL / "mods" / "roles" / name.strip("`")).is_file(), name


def test_orchestrate_reads_the_long_procedures_only_when_it_runs_them():
    """G028: `who` read three procedures to print a table."""
    orchestrate = text("mods/roles/modes/orchestrate.md")
    assert "Read them from disk at the start of every run that opens or ends the day or takes an item" in orchestrate
    assert "`who`, `status`, `stop`, and `config` need none of them" in orchestrate
    assert "with a stage under way, `stop` reads `templates/team.md` `<item>` to record its reply" in orchestrate


def test_go_on_reads_the_plan_shape_from_the_help_of_start():
    """G061: 271 lines of help were read for twelve."""
    assert "`go_on.py start --help` for the plan shape" in text("modes/go-on.md")
    assert "`go_on.py --help`" not in text("templates/go-on-terms.md")


def test_the_security_review_reads_its_table_before_any_section():
    """G062: the whole checklist was read to pick the sections that apply."""
    step1 = text_of(raw("modes/review.md").split("## security-review")[1], "1. Read", "2. For each item")
    assert "only down to the heading of section A" in step1 and "then read only those" in step1
    assert "every section of every row that matches" in step1 and "never all" not in step1
    assert raw("templates/security-review.md").index("| The diff touches | Sections |") < raw(
        "templates/security-review.md").index("## A. ")


def test_overview_loads_the_roles_block_only_with_the_mod_on():
    """G088: a quarter of the mode was about a mod most users leave off."""
    overview = text("modes/overview.md")
    assert ("- When the roles mod is on (`templates/router-cases.md` § Roles mod), also its runs, as "
            "`mods/roles/templates/overview.md` says.") in overview
    assert "`stages/decisions.md`" not in overview


def test_the_boundary_questions_moved_with_no_new_condition():
    """The move limited them to four kinds of change; a stored null or a hand-written row type fell outside."""
    section = text("templates/review-depth.md").split("## Boundary questions")[1].split("## Threat model")[0]
    assert section.strip().startswith("From level 3, ask each one the diff reaches:")


def test_taskdocs_says_where_the_tracker_is_read():
    """SKILLS-64: `start` and `resume` said to read the tracker, not how, and both runs reported it out of reach."""
    mode = text("mods/taskdocs/modes/taskdocs.md")
    assert "the source in `config.py get routine.sources` (the skill's `scripts/`) that matches its id" in mode
    assert "the tracker read now, as `start` step 1 does" in mode


def test_the_router_sends_a_plan_of_several_sessions_to_spec():
    """SKILLS-53: asked to start a ten-phase plan, the run offered `implement` on phase 1."""
    row = next(line for line in raw("SKILL.md").splitlines() if line.startswith("| `implement` |"))
    assert "The plan spans sessions and has no spec or tickets yet, even to start its first phase: `spec`" in row


def test_the_standup_names_no_commit_or_branch():
    assert "no commit hash, branch, or path" in text("modes/routine.md")


def test_review_reports_after_the_checks_of_the_level():
    """G086: the report was step 7, and steps 8 and 9 said they ran before it."""
    review = text("modes/review.md")
    order = [review.index(s) for s in ("7. Run what the level adds", "8. Before reporting a check", "9. Report: the level")]
    assert order == sorted(order)
    assert "findings list of `## 2` step 9" in review and "Report as `## 2` step 9 says" in review
    assert "skipped per step 8" in review and "step 7's report" not in review


def test_review_with_the_level_given_reports_only_the_axis_it_rated():
    """G043: a given level skips the axes but for Criticality, and the report asked for all of them."""
    assert "the level and the axis ratings (only Criticality's when the level was given)" in text("modes/review.md")


def test_a_required_check_the_diff_broke_never_merges_with_caveats():
    """G044: such a check met both `merge with caveats` and `do not merge`."""
    report = text("templates/review-report.md")
    caveats = report[report.index("- `merge with caveats`"):report.index("- `do not merge`: a")]
    assert "no required check failing because of the diff" in caveats


def test_the_refuter_can_be_given_a_working_tree():
    """G045: only the reviewers' brief had a form for a target with no sha."""
    panel = text("templates/review-panel.md")
    assert panel.count("or: working tree, files <list>") == 2


def test_the_level_5_panel_runs_after_every_other_check_and_reports_once():
    """Codex on batch 6: the panel ran in step 5 and reported, before security-review and the full suite."""
    review = text("modes/review.md")
    step5 = review[review.index("5. From level 3, keep"):review.index("6. Run security-review")]
    step7 = review[review.index("7. Run what the level adds"):review.index("8. Before reporting a check")]
    assert "panel" not in step5 and "at level 5, the full suite and the benchmarks, then, last, `## panel`" in step7
    assert "At level 5 it runs last and its findings go into the one report of `## 2` step 9" in review


def test_overview_writes_no_settings():
    """G038: a read-only mode ran the Setup of `routine`, which writes them."""
    step1 = text_of(raw("modes/overview.md"), "1. Read the settings", "2. Read `todo.md`")
    assert "run the Setup" not in step1 and "`/jsmd routine` sets them up" in step1 and "stop" in step1


def test_routine_end_reads_the_day_it_closes_and_no_other():
    """G039: reviews of others' PRs were never found, and a past date took in later days. G099: closing Monday on
    Wednesday stopped what Tuesday started."""
    end = text_of(raw("modes/routine.md"), "## end", "## standup")
    for query in ("--author=@me --created=<day>", "--author=@me --merged-at=<day>", "--reviewed-by=@me"):
        assert query in end, query
    assert "`submittedAt`, a UTC time, falls within `<day>`" in end and "--author=@me --updated" not in end
    assert '--updated=">=<date>T00:00:00<offset>"' in end and "`date -d <date> +%:z`" in end  # not today's offset
    assert "whose `open_since` is on `<date>` or before" in end
    # Codex on batch 6: with "today" meaning the date asked for, a past date still took the bare `stop`
    assert '"today" means it' not in end and "when `<date>` is the machine's own date" in end
    assert "24:00" not in end and "`<day>` is `<date>T00:00:00<offset>..<date>T23:59:59<offset>`" in end
    assert end.count("--limit 1000") == 1 and "a list that comes back full is incomplete" in end


def test_routine_end_stops_at_the_record():
    """G066: its last step offered a standup text, against the router's "report its result and stop"."""
    assert "Offer a standup" not in raw("modes/routine.md")


def test_routine_promises_no_default_directory():
    """G085: the schema requires `dir`, and todo.py and lead.py refuse without it."""
    assert "(default `$HOME" not in raw("modes/routine.md")


def test_backlog_excludes_files_and_not_their_folder():
    """G040: a pattern for the folder also hid a file there that is not ours."""
    step5 = text_of(raw("modes/backlog.md"), "5. With `track: local`", "6. With `track: commit`")
    assert "`/<dir>/`" not in step5 and "the printed `pattern` of each path" in step5
    assert "`taken_back`" in step5 and "ask for another folder" in step5
    assert "the folder is listed" not in raw("config.schema.json").split('"backlog_track"')[1].split('"enum"')[0]


def test_pr_asks_before_it_records_a_backlog_action():
    """G035: `pr` starts by itself, and it wrote to the backlog, which asks first."""
    step = text("modes/pr.md").split("10. When the user opens PRs")[1].split("## Stop when")[0]
    assert "with `conduct.offer: suggest`, name `/jsmd backlog need` instead" in step
    assert "ask in one line whether to record" in step and "`conduct.start` lists `backlog`" in step


def test_investigate_with_no_fix_yet_puts_the_check_in_the_plan():
    """G037: the mode ends on a fix plan, and a step asked for a run on the fix."""
    steps = text("modes/investigate.md")
    assert "with none yet, the fix plan names that check" in steps
    assert "Valid input: the fix goes in the code that broke on it. Invalid: in what wrote it" in steps  # Codex, batch 6


def test_estimate_gives_each_target_its_own_sentence():
    """G042: one sentence had one `n` for two dates that come from two samples, one of which may be refused."""
    step5 = text("modes/estimate.md").split("5. Offer the sentence")[1].split("## Stop when")[0]
    assert "one per target shown, each with its own `n`" in step5 and "with criterion `all`" in step5
    assert "ready by `<date>`, in production by" not in step5


def test_cite_reads_the_code_before_it_builds_the_evidence():
    """G052: the check of a stale doc came after the answer was written, so its quotes skipped find_quote.py."""
    cite = text("modes/cite.md")
    assert cite.index("For a doc that may lag the code") < cite.index("3. Record each evidence item")
    assert "an evidence item like any other" in cite and "check the code before relying" not in cite
    assert "Locate every quote, the code's included," in cite and "Having read the line in the file is not locating it" in cite


def test_guide_may_end_with_chapters():
    """G092: step 4 allows chapters, and the end asked for levels 0 to 100."""
    assert "covers its levels or chapters" in text("modes/guide.md") and "covers levels 0" not in text("modes/guide.md")


def test_brief_reads_recorded_false_as_no_work_state():
    """G100: an item on the board with only its `add` event also prints `recorded: false`."""
    step4 = text("modes/brief.md").split("4. Add the item's personal state")[1].split("5. Check the screen")[0]
    assert "it has no events" not in step4 and "`todo not started`" in step4 and "`todo none`" in step4


def test_every_minutes_list_carries_the_quote():
    """G106: every item needs a located quote, and the Open row had no place for it."""
    table = raw("modes/minutes.md").split("| List | Each item |")[1].split("- The timestamp")[0]
    rows = [r for r in table.splitlines() if "doc@" in r]
    assert len(rows) == 4 and all("· quote |" in r for r in rows)


def test_build_has_a_fallback_for_each_null():
    """G049: `config.py branch` prints a null branch or base when `git` is set without that habit."""
    build = text("mods/roles/templates/build.md")
    assert "`branch: null`" in build and "`team/<item>`" in build and "`base: null`" in build


def test_taskdocs_start_takes_no_acceptance_criterion_from_the_description():
    """SKILLS-72: `start` wrote criteria drawn from the description, and no open question said the ticket had none."""
    start = " ".join(text("mods/taskdocs/modes/taskdocs.md").split("## start")[1].split("## log")[0].split())
    assert ("A criterion is what the ticket labels as one (acceptance criteria, \"done when\"), in a field of its own or "
            "inside the description") in start
    assert ("The rest of the description is not one, a checklist with no such label included, even when it says when or "
            "how the work is done") in start
    assert ("With none, leave Acceptance criteria empty and add the Open questions row \"The ticket states no "
            "acceptance criteria: what are they?\"") in start
    assert "when the tracker was not read, the row says that instead" in start


def test_taskdocs_can_stop_after_a_read():
    """G112: `list` and `show` write no file, and the only end was a written one."""
    stop = text("mods/taskdocs/modes/taskdocs.md").split("## Stop when")[1].split("## Pitfalls")[0]
    assert "`list` and `show`: the output is shown" in stop


def test_the_router_lets_a_mode_send_you_to_another_file():
    """G089: "Read only the one you run" went against the modes that say to read another."""
    router = text("SKILL.md")
    assert "Read only the one you run" not in router
    assert "Read the one you run, and another only where it sends you." in router
    design = (SKILL.parents[1] / "docs/DESIGN.md").read_text(encoding="utf-8")
    assert "or when the mode that runs sends it there" in " ".join(design.split())


def test_the_never_unasked_tier_is_not_about_a_reader():
    """G064: `brief` and `investigate` start by themselves, each with a subagent that only reads."""
    tier = text("SKILL.md").split("- **Never unasked:**")[1].split("| Mode | Use when |")[0]
    assert "they start agents that change things, spend a run's budget, or reach people outside" in tier


def test_the_scripts_take_the_ids_of_a_local_item_and_of_a_note():
    """G067 and G096: both were computed by hand."""
    adding = text("modes/todo.md").split("## add")[1].split("## review")[0]
    assert "`todo.py add --name" in adding and "raise the marker" not in adding
    memory = text("modes/memory.md")
    assert "sha256sum" not in memory and "`scripts/aimem.py add`" in memory.split("4. You write only")[1].split("5. ")[0]


def test_go_on_resume_shows_the_state_before_the_yes():
    """The typed `resume` was read as the yes in some runs and not in others (eval rul67)."""
    step3 = text("modes/go-on.md").split("## resume")[1].split("## stop")[0].split("3. ")[1]
    assert "Show the state, what you released, and what goes out next, and ask" in step3
    assert "the `resume` they typed came before that state and is not the yes" in step3


def test_todo_setup_sends_a_new_local_item_to_the_script():
    setup = text("modes/todo.md").split("## Setup")[1].split("## The tracker rule")[0]
    assert "`todo.py add --name`" in setup and "a tracker item's new line" in setup and "a new item, a removed one" not in setup


@pytest.mark.parametrize(("path", "line"), [
    ("modes/write.md", "Do not recast a mechanical rule"),
    ("modes/memory.md", "Do not create a second note for the same subject"),
    ("modes/memory.md", "Do not delete a note that should be revoked"),
    ("modes/wayfind.md", "Parallel sessions repeat answered questions"),
    ("modes/cite.md", "only loosely related"),
    ("mods/roles/modes/orchestrate.md", "A second copy of `lead`"),
])
def test_pitfalls_that_repeat_a_step_are_gone(path, line):
    """G060, G065, G068, G090, G091, G094: each said again what a numbered step already orders."""
    assert line not in text(path)


def test_the_steps_those_pitfalls_repeated_still_say_it():
    assert "Put mechanical rules in checks" in text("modes/write.md")
    assert "do not duplicate" in text("modes/memory.md") and "Revoke, never delete" in text("modes/memory.md")
    assert "Do not repeat answered questions" in text("modes/wayfind.md")
    assert "Drop any item scoring below 5" in text("modes/cite.md")
    assert "nothing else of theirs is restated or changed here" in text("mods/roles/modes/orchestrate.md")


def test_the_measured_size_of_the_session_rules_is_current(tmp_path, run_script):
    """G069: the two numbers in DESIGN.md stayed as the mode files grew."""
    design = " ".join((SKILL.parents[1] / "docs/DESIGN.md").read_text(encoding="utf-8").split())
    said = re.search(r"about ([\d,]+) characters for `focus` and ([\d,]+) for `lean`", design)
    tokens = re.search(r"roughly (\d+) and (\d+) tokens", design)
    for mode, number, count in zip(("focus", "lean"), said.groups(), tokens.groups()):
        config = tmp_path / f"{mode}.json"
        config.write_text(json.dumps({"version": 1, "reply": {mode: True}}), encoding="utf-8")
        printed = run_script("config.py", "--file", config, "session").stdout
        rules = printed[printed.index("## Steps"):].split("\n- Before answering a request")[0]
        assert abs(len(rules) - int(number.replace(",", ""))) < 150, (mode, len(rules))
        assert abs(len(rules) / 4 - int(count)) < 40, (mode, len(rules) / 4)


def test_the_eval_budget_in_the_docs_follows_the_case_files():
    """G059: README.md gave the size the suite had 28% earlier."""
    root = SKILL.parents[1]
    cases = [json.loads(line) for path in sorted((root / "evals").glob("*.jsonl"))
             for line in path.read_text(encoding="utf-8").splitlines()]
    rivals = sum(bool(case.get("competitors")) for case in cases)  # run in an arm of their own, and not judged
    judged = len(cases) - rivals
    sessions = 2 * judged + rivals
    for name in ("README.md", "evals/README.md", "evals/run.py"):
        body = " ".join((root / name).read_text(encoding="utf-8").split())
        said = re.search(r"about (\d+) sessions plus (\d+) judge calls", body)
        assert abs(int(said[1]) - sessions) <= sessions / 20, (name, sessions)
        assert abs(int(said[2]) - judged) <= judged / 20, (name, judged)


def test_implement_runs_a_behaviour_change_and_tries_to_break_it_before_review():
    """SKILLS-81: no mode asked to run what was built; tests, lint, and the suite were the whole check."""
    step7 = text_of(raw("modes/implement.md"), "7. For a single ticket", "8. Write the commit")
    assert step7.index("once at the end, run the full relevant suite") < step7.index("§ Run it") < step7.index("Run `review`")
    assert "A diff of only docs, tests, or comments skips it." in step7
    assert "neither the run above nor a look at your own diff stands in for it" in step7  # half the trivial runs did that
    run_it = " ".join(raw("templates/implement-reference.md").split("## Run it")[1].split("## Light")[0].split())
    assert "the repo's own `verify` skill when it has one" in run_it
    assert "never production or a real external service" in run_it and "a copy of the data" in run_it
    assert "still waits for the user's yes" in run_it
    assert "For `trivial`, skip step 3." in run_it and "the same action twice" in run_it
    assert "never let the passing tests stand in for it" in run_it


def test_a_break_found_by_running_it_is_fixed_checked_again_or_asked_about():
    """Review of SKILLS-81: the fix skipped lint and the suite, and one in older code widened the scope unasked."""
    run_it = " ".join(raw("templates/implement-reference.md").split("## Run it")[1].split("## Light")[0].split())
    assert "A break the change causes, wherever it shows: write the test that fails on it, fix it, then repeat the run" in run_it
    assert "typecheck, lint, and the full relevant suite" in run_it
    assert "A defect that was there before the change, even one only the change brings out, falls under shared rule 11" in run_it
    assert "it blocks the task, so ask (a `go-on` worker reports `needs-user`)" in run_it


def test_revise_runs_its_fix_before_it_reviews_and_commits():
    fix = " ".join(raw("templates/implement-revise.md").split("## Fix")[1].split("## Verify")[0].split())
    assert fix.index("`templates/implement-reference.md` § Run it") < fix.index("Run `review`") < fix.index("then commit")


def test_a_bugfix_goes_without_a_failing_test_only_when_no_test_can_show_it():
    """#154: a visual or physics bug may have no practical test. The written reproduction must not become the way out
    of a test that is only hard to write."""
    step4 = text_of(raw("modes/implement.md"), "4. Let the type", "5. Restate")
    assert "- `bugfix`: a failing test that reproduces the failure, before any fix." in step4
    assert ("Only for a `bugfix` whose failure is seen, heard, or felt and leaves no value a test in this repo can "
            "read, `templates/implement-proof.md` replaces the test below.") in step4
    assert "A test that is only hard to write stays required." in step4
    proof = text("templates/implement-proof.md")
    look, before, after = (proof.index(f"## {n}. ") for n in (1, 2, 3))
    for part in ("a test in this repo can read, and when there is one, leave this file and write the failing test",
                 "the test is hard or slow to write, the area has none yet, the fix is one line, the cause is already",
                 "A test that repeats the fix (its constant, its style line), or that checks a model you wrote",
                 "`No test: <the values and seams you looked at> · <why none of them shows the failure>`",
                 "name the tool and install nothing",
                 "A `go-on` worker stops here and reports `needs-user` with that line: a `go-on` item still needs a "
                 "test that fails without the change, so a worker never uses the steps below."):
        assert part in proof[look:before], part
    assert "unless its brief" not in proof
    assert "For each step, a test that fails without it: prove it by removing the step in a copy" in text(
        "templates/go-on-brief.md")
    for part in ("how a broken and a correct run each end",
                 "run it twice from a clean start and capture the broken end",
                 "Write no fix until a run has shown the broken end.", "ask the user to run it, and wait"):
        assert part in proof[before:after], part
    for part in ("the same scene from the same start with the same settings", "`fix not confirmed`",
                 "look once more for a test that fails without the fix",
                 "it replaces the `No test` line, and the commit gets no `Not-tested:` trailer",
                 "Report the scene with its two ends, and one line each for before and after",
                 "When step 3 found no test, also report the `No test` line and give the commit a `Not-tested:` "
                 "trailer with the same reason."):
        assert part in proof[after:], part
    assert "Report the `No test` line" not in proof[after:]
    assert "or step 8's written reproduction when no test can show it" in text("modes/investigate.md")


def test_review_judges_by_the_product_docs_of_the_base():
    """SKILLS-82: with many docs none was read, and a branch must not loosen the rule it is judged by."""
    step2 = text_of(raw("modes/review.md"), "2. Collect what the chosen level needs", "3. Keep Standards findings")
    assert "standards (AGENTS.md, CLAUDE.md, `PRODUCT.md`, `DESIGN.md`," in step2
    assert step2.index("Read at the comparison branch's tip") < step2.index("each opened whole, never searched by keyword")
    assert "is still judged by the old one, and gets one line asking the user to confirm the edit" in step2
    brief = raw("templates/review-panel.md").split("## Role brief")[1]
    assert "for PRODUCT.md and DESIGN.md, the command\n`git show <comparison branch's tip>:<path>`" in brief
    assert "or the path at the target in a whole-repository review" in brief
    assert "run a RULES command as given" in " ".join(brief.split())
    refuter = " ".join(raw("templates/review-panel.md").split("CLAIMS:")[1].split())  # it dropped what the role had found
    assert "a rule the change edits still holds as RULES gives it" in refuter
    assert "\nRULES: <as in the role brief>\nCLAIMS:\n" in raw("templates/review-panel.md")


def test_security_review_reads_the_threat_model_of_the_base():
    """SKILLS-82: an accepted risk came back as a finding, and a reporting policy passed for a model."""
    step1 = text_of(raw("modes/review.md").split("## security-review")[1], "1. Read", "2. For each item")
    assert "`templates/review-depth.md` § Threat model" in step1  # not in the checklist, which a user can replace
    section = raw("templates/review-depth.md").split("## Threat model")[1]
    assert all(len(line) <= 120 for line in section.splitlines())
    model = " ".join(section.split())
    assert "`git ls-tree -r --full-tree --name-only <sha> | grep -iE 'security|threat'`" in model  # from any folder
    assert "only says how to report a vulnerability is not one" in model
    assert "or by the name AGENTS.md or CLAUDE.md gives it at that sha" in model
    assert "never from the diff" in model and "A diff that adds or edits a model gets one line" in model
    assert "Check what it defends even when no row of the checklist's table matches." in model
    assert "it stays out of the findings list and of any findings tool" in model
    assert "`Accepted by <model path>:<line>: <file:line> · <the candidate>`" in model
    assert "Another actor, other data, or a wider reach than the accepted risk names keeps it a finding" in model
    assert "It never lowers an axis rating or the review level." in model
    assert "`Threat model: <path@sha | none>`" in model


# Lessons from ECC and gstack (refs/notes/ecc.md, refs/notes/gstack.md)

def test_review_says_what_it_will_run_before_running_someone_elses_pr():
    """SKILLS-95, E-01: the tests of someone else's PR ran with no word on what they would execute."""
    step1 = text_of(raw("modes/review.md"), "1. Pin the target", "2. Collect what the chosen level needs")
    pr = step1[step1.index("For someone else's PR"):]
    assert "Its code is untrusted: before the first command that runs it" in pr
    assert "(build scripts, hooks, test config, dependencies)" in pr
    assert "tell the user each command you will run and the path it runs in" in pr
    assert pr.index("tell the user each command") < pr.index("Remove the worktree after")


def test_merge_needs_a_review_that_ran_whole():
    """SKILLS-95, E-07: a skipped check or a silent panel role was a footnote, and the verdict could still be merge."""
    report = text("templates/review-report.md")
    merge = report[report.index("- `merge`:"):report.index("- `merge with caveats`")]
    assert "the review ran whole: every check of the chosen level ran, none reported skipped" in merge
    assert "every role answered" in merge
    caveats = report[report.index("- `merge with caveats`"):report.index("- `do not merge`: a")]
    assert "A review that did not run whole is at best this verdict: name on the verdict line" in caveats
    assert "each panel role that failed or gave no answer" in caveats and "never only below it" in caveats
    assert "a skipped check or a silent panel role bars a PR's `merge`" in text("modes/review.md")


def test_review_treats_a_loosened_test_with_no_reason_as_a_finding():
    """SKILLS-95, G-04: only the author was told not to loosen a check; no reviewer looked for one."""
    review = text("modes/review.md")
    assert "At every level, check each test or check the diff loosens, as `templates/review-levels.md` § " \
           "Loosened checks says." in review
    levels = text("templates/review-levels.md")
    section = levels[levels.index("## Loosened checks"):levels.index("## Axes")]
    for part in ("threshold or tolerance widened", "case or assertion removed", "skipped or marked expected to fail",
                 "silences the failure the check was written to catch",
                 "No reason stated there: a finding at that line", "Never accept it yourself."):
        assert part in section, part
    reviewer = text("mods/roles/prompts/reviewer.md")
    assert "test or check the change loosens (a threshold widened, a case removed, a skip) with no reason stated" \
           in reviewer


def test_lean_agent_definitions_sit_beside_the_investigator():
    """SKILLS-93: a generic subagent starts with a context several times larger than one with few tools."""
    tools = {"investigator": "Bash", "reader": "Bash, Read", "builder": "Bash, Read, Edit, Write"}
    for name, line in tools.items():
        definition = raw(f"templates/agents/{name}.md")
        front = definition.split("\n---\n")[0].splitlines()
        assert front[:2] == ["---", f"name: {name}"] and f"tools: {line}" in front
        assert "Start it only when a jsmd mode asks for it." in definition
    for name in ("reader", "builder"):
        assert "Reply in the shape the brief names and nothing else" in raw(f"templates/agents/{name}.md")
    assert "change nothing" in text("templates/agents/reader.md")


def test_the_review_panel_starts_its_roles_and_refuters_as_the_reader_only_where_installed():
    panel = text("templates/review-panel.md")
    assert ("Start each as the `reader` agent type where the harness has it installed (`templates/agents/reader.md`)"
            in panel)
    assert ("where it has no such type, start a plain subagent with the same brief, and do not report the missing type"
            in panel)
    assert "A refuter runs as the `reader` on the same terms as the roles." in panel
    readme = " ".join((SKILL.parents[1] / "README.md").read_text(encoding="utf-8").split())
    assert "cp skills/jsmd/templates/agents/*.md ~/.claude/agents/" in readme


def test_roles_stages_and_go_on_workers_start_as_the_lean_types():
    """SKILLS-93: the type follows `writes`; a missing type, or a tool the type lacks, falls back to the general agent."""
    types = text("templates/agent-types.md")
    for part in ("(a `go-on` worker, a role whose `writes` is not empty): `builder`",
                 "(a role whose `writes` is `[]`): `reader`", "The general agent instead, when the work needs what the type lacks",
                 "a subagent of its own (the panel's)", "same prompt, description, model, and effort",
                 "the general agent with the same brief, and do not report the missing type"):
        assert part in types, part
    pointer = "as the agent type `templates/agent-types.md` (the skill's folder) gives for its `writes`"
    for name in ("team", "plan-candidates", "go-on-reviews"):
        assert text(f"mods/roles/templates/{name}.md").count(pointer) == 1, name
    assert "the type `templates/agent-types.md` gives (the `builder` where installed)" in text("templates/go-on-terms.md")
    builder = text("templates/agents/builder.md")
    assert "Leave nothing running when you reply" in builder and "Run nothing in the background" not in builder


def test_the_review_level_comes_from_risk_and_size():
    """Benchmark of 2026-12-27: a small fix rated high on two axes got the panel, at 8.4 times the price of no skill,
    and the panel found nothing; level 2 was never recommended."""
    levels = raw("templates/review-levels.md")
    section = levels[levels.index("## Level\n"):levels.index("## Loosened checks")]
    rows = {cells[0]: cells[1:] for cells in ([c.strip() for c in line.strip("|").split("|")]
                                             for line in section.splitlines() if line.startswith("| "))}
    assert rows["Axis ratings"] == ["small", "medium", "large"]
    assert rows["All low"] == ["1", "1", "2"] and rows["Any medium, none high"] == ["2", "3", "3"]
    assert rows["One high"] == ["4", "4", "4"] and rows["Two or more high"] == ["4", "5", "5"]
    flat = " ".join(section.split())
    assert "`small` is at most 50 changed lines in at most 3 files" in flat
    assert "`large` is over 400 changed lines or over 10 files" in flat
    assert "Size never switches off the security-review step" in flat
    assert all(level in ("4", "5") for name in ("One high", "Two or more high") for level in rows[name])
    assert "Uncommitted work counts the lines of its untracked files too." in flat
    assert ("read `trivial` as all low, `standard` as any medium, and `critical` as one high, or as two or more when "
            "that many axes were rated high") in flat
    step3 = text_of(raw("modes/review.md"), "3. Recommend exactly", "4. Show the table")
    assert "the level `templates/review-levels.md` § Level gives for those ratings and the diff's size" in step3
    assert "all low → 1" not in step3 and "Never adjust the recommendation yourself" in step3


def test_the_implement_report_does_not_repeat_the_axis_ratings():
    """Benchmark of 2026-12-27: the lowest marks for the report written for a person quoted the class and axis lines."""
    step9 = text_of(raw("modes/implement.md"), "9. A worker reports", "10. If a test")
    assert "Outside a worker, the final report opens with what was built and the check that shows it." in step9
    assert ("Class, review level, and size share one line, and the axis ratings are repeated only when step 7 changed "
            "them.") in step9
    report = text("templates/review-report.md")
    assert "Called from `implement` step 7, leave the ratings out unless that step changed them." in report


def test_the_panel_is_sized_by_the_diff_and_names_a_model_on_every_call():
    """Benchmark of 2026-12-27: the six-role panel was the largest cost the skill's own text explained, and no
    subagent call named a model or an effort."""
    panel = text("templates/review-panel.md")
    step1 = panel[panel.index("1. Pick roles"):panel.index("2. Start one subagent")]
    for part in ("with none named, all six when run alone or by the roles mod",
                 "at level 5 the ones the diff calls for, one line naming those left out and why",
                 "- `dev` and `qa`: always.",
                 "- `tech-lead`: the diff is `large` (`templates/review-levels.md` § Level), crosses a module or service "
                 "boundary, changes a schema, a migration, or a contract others call, or is rated high on Reversibility "
                 "or Cost.",
                 "- `team-lead`: the diff is `large`, or another consumer, job, or team must change or be told.",
                 "- `product`: the spec, ticket, or request has a criterion a user can see.",
                 "- `context`: the item has context paths.",
                 "A role the diff does not call for is left out, not skipped: it bars no verdict and step 7 does not "
                 "list it.",
                 "A role the user named, or one of all six, is skipped when its input is missing"):
        assert part in step1, part
    for part in ("Name a model and an effort on every call: for a role, the cheapest model the harness offers that is "
                 "no weaker than its mid tier and no dearer than the session's, at medium effort.",
                 "Where the call takes no model or effort, or refuses the one named, go on with the harness default and "
                 "say so.",
                 "With no candidate, start no refuter.",
                 "one for all candidates when there are three or fewer, else one per file that has any, three at most",
                 "It runs at high effort, on the session's model or another the harness offers that is no weaker and no "
                 "dearer",
                 "then the roles skipped for a missing input or failed.",
                 "8. After the fixes, start no role again: one refuter rechecks the earlier findings and reads the fix "
                 "diff."):
        assert part in panel, part
    assert "use it for the refuters" not in panel and "never the harness default" not in panel
    assert "a refuter for each finding" not in text("templates/review-depth.md")


def test_axes_are_rated_by_what_the_change_does():
    """Benchmark of 2026-12-27: small changes in sensitive files were rated critical by the file's domain."""
    levels = text("templates/review-levels.md")
    axes = levels[levels.index("## Axes"):levels.index("| Axis | Question |")]
    for part in ("Rate each axis by what the changed lines do, never by where the file lives",
                 "- `low`: nothing a user, a caller, or a stored record can tell apart. The wording of a message, a "
                 "comment, or a log line; a rename of a name nothing outside the diff reads; a test.",
                 "- `medium`: behaviour changes, with limited reach, and a revert undoes it.",
                 "- `high`: a named effect that is wide or lasting.",
                 "checks, grants, charges, deletes, keeps, sends outside, exposes, or locks",
                 "Which data a log line or a message carries counts as exposing; its wording does not.",
                 "A dependency or runtime bump is rated by what the dependency does",
                 "An axis rated medium or high carries one line of evidence naming that effect; `low` needs none."):
        assert part in axes, part
    assert "generated or binary assets, and test files" in levels
    step1 = text_of(raw("modes/implement.md"), "1. Classify", "2. Say")
    assert "on what the planned change does, with evidence only for an axis not rated low" in step1
    review = text("modes/review.md")
    assert "low, medium, or high risk by what the changed lines do" in review
    assert "1. Read the changed file list (for uncommitted work, `## 2` step 1's), the diff and its size" in review
    assert "from the changed file list" not in review and "Read only the changed file list" not in review


def test_implement_rates_again_as_built_and_reviews_levels_1_and_2_itself():
    """Benchmark of 2026-12-27: reading the skill took a third of a simple session or more. A second reader: a change
    that turns out riskier while it is built must not be committed unseen."""
    step7 = text_of(raw("modes/implement.md"), "7. For a single ticket", "8. Write the commit")
    assert ("Before `review`, rate the axes again on the diff as built. A class above the one step 2 showed: show the "
            "new ratings and wait before the commit; a `go-on` worker reports `needs-user`.") in step7
    assert step7.index("rate the axes again on the diff as built") < step7.index("- Run `review` on the diff")
    assert ("At levels 1 and 2 follow `templates/implement-reference.md` § Light review; from level 3, read "
            "`modes/review.md`, follow it, and report its result.") in step7
    light = text("templates/implement-reference.md")
    light = light[light.index("## Light review"):]
    for part in ("The diff is `git diff <base>` plus the untracked files", "in `revise`, the fix diff",
                 "obvious bugs, and every criterion covered",
                 "a changed file that serves no criterion, and is not its test or doc, is a finding",
                 "§ Loosened checks",
                 "AGENTS.md, CLAUDE.md, `.claude/docs/`, other agents' rule files (`.agents/`, `.cursor/rules/`, "
                 "`.github/copilot-instructions.md`, `GEMINI.md`), `REVIEW.md`, contributing docs, `PRODUCT.md`, "
                 "`DESIGN.md`, and the lint config",
                 "A rule file the diff edits is read at `<base>`, and the edit gets one line asking the user to confirm",
                 "Run the tests the diff adds, changes, or covers; before reporting one as skipped, try another way",
                 "When Criticality as built is medium or high, open `modes/review.md` and run its `## security-review`.",
                 "`Review: level <n> ·", "then each question for the user from steps 2 and 3",
                 "then the lines `## security-review` step 5 asks when it ran",
                 "A finding is fixed and its check rerun before the commit, or reported as not fixed."):
        assert part in light, part
    assert ("Do not read again a part of a mode or template file whose text is still in your context."
            in text("SKILL.md"))
    step9 = text_of(raw("modes/implement.md"), "9. A worker reports", "10. If a test")
    assert ("Below level 4 it fits in ten lines besides the lines a step asks for (each run, each `Touches` difference, "
            "each finding, each question, the security review) and what was not checked.") in step9
    assert ("Besides the code, its tests, and what a step or a shared rule asks for, write no file: no notes or summary "
            "of your own.") in step9
    step2 = text_of(raw("modes/implement.md"), "2. Say", "3. Check")
    assert "Without that setting, say the build runs on this session's model; for `critical`, recommend in words" in step2


# The short path: what a simple change reads (docs/efficiency-targets.md)

def test_what_only_some_cases_read_stays_out_of_the_short_path():
    """A simple change reads these four files; each part below moved out, with its condition left behind."""
    short = {name: text(name) for name in ("SKILL.md", "modes/implement.md", "templates/review-levels.md",
                                           "templates/implement-reference.md")}
    moved = {
        "templates/router-cases.md": ("c) delegate it to another agent", "resolves `scripts/` and `templates/` against",
                                       "The main chain is `grill", "with no `Call:` line", "holds only rules, on only"),
        "templates/shared-rules.md": ("run `ref <repo> --fetch` once", "`git diff --stat <old sha>..<sha>",
                                      "when a small probe change is cheap and safe", "never covers a message for an external place", "A dry run writes the plan"),
        "templates/artifacts.md": ("| Rejected ideas |", "the subagent `investigate` and `support` hand checks to"),
        "templates/implement-ticket.md": ("the brief sets the class, model", "`git diff --name-status -M <from>`"),
        "templates/implement-cases.md": ("Its empty diff is no `Touches` deviation", "git merge --ff-only"),
        "templates/review-depth.md": ("| Level | Adds |", "An integration built against a mock", "`Threat model: <path@sha"),
    }
    for template, parts in moved.items():
        assert any(f"`{template}`" in body for body in short.values()), template
        for part in parts:
            assert part in text(template), part
            assert not any(part in body for body in short.values()), part


def test_a_conduct_rule_and_a_live_change_send_you_to_their_limits_first():
    router = text("SKILL.md")
    assert ("is a standing yes for this rule's own ask only. Before you act on one, read its limits in "
            "`templates/shared-rules.md` § Standing yes.") in router
    assert "read `templates/shared-rules.md` § Live systems before the first change and follow it" in router
    limits = text("templates/shared-rules.md")
    assert "It never covers a push, a merge, a delete, or a publish." in limits
    assert "created under `umask 077`, with secret values masked" in limits
