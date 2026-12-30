#!/usr/bin/env python3
__doc__ = """Check the jsmd roles mod's map and print, from it, who runs each stage of a risk level and a role's brief.

The map (roles.json, version 1):

  classes   {"trivial": n, "standard": n, "critical": n}: the level each risk class starts at, strictly
            increasing (trivial < standard < critical)
  options   optional; its only key is alignment_covers_pr (true or false, false when left out): whether the yes
            to the alignment page also covers what the page's covers lists. list prints it
  roles     <id>: {display, model, effort, prompt, returns, writes}. The id matches ^[a-z][a-z0-9_-]{0,23}$ and
            is not "user"; display is the plain name a user sees; model and effort are a string or null (null
            falls back to dispatch.<class> in the settings); prompt is a file path relative to the map's folder;
            returns is the non-empty list of fields the role replies with, each ^[a-z][a-z0-9_]*$; writes is what
            it may write, one line each with no comma (empty: read only). No list holds an entry twice. A role
            named refine returns exactly readiness, checks, needs, constraints, verdict, and not_checked
            (scope_check may be listed too)
  levels    "1".."5": {stages: [{stage, roles, text_only?, panel?}], gates: [{after, who}], review_rounds,
            after_last_round}. Every level has one stage named build that names one role, the worker, and after
            it a stage named review, whose roles do not include the worker. text_only, when present, is the
            non-empty part of a stage's roles that runs for a text-only item. who is "user" or a role some stage
            of the level names. A stage named <x>-review reviews the stage <x>, which must come before it (the
            stage named review keeps its own rules). The level's alignment gate is its last gate with who "user"
            before build; a level may have none. No two distinct (stage, role) pairs across the map may share the
            reply file name <stage>-<role>.json.
            review_rounds is an integer from 0 to 5; after_last_round is "ask-user" or "stop". Both are
            required

Where the map is: --map PATH; else mods.roles.settings.map in the settings (~ expanded); else the roles.json
beside this script's folder. Prompt paths resolve from the folder of the map in use. Blank text counts as empty.

Profiles: mods.roles.settings.profiles, an object from name to profile. A name matches ^[a-z][a-z0-9-]{0,23}$ and
is not "default", which means no profile: the map as it is. A profile holds only what differs from the map, and
every key is optional:
  only_in              absolute or ~/ folders where profile pick takes the profile
  models               {plan, build, review, delivery}, each {model, effort}, either one optional. Per level, plan
                       is the roles of the stages before build, build its role, review the roles of the stage
                       named review, delivery the roles of the stages after it. Their source is then "profile"
  tendencies           1 to 10 lines of at most 300 characters, given to every role in its brief
  stops                map (as the map); alignment-and-delivery (of the gates with who user, only the level's
                       alignment gate and the one after ship stay); delivery (only the one after ship). A gate
                       whose who is a role always stays
  review_rounds        0 to 5, and after_last_round, ask-user or stop: in place of the map's, at every level
  plan_review          false: every stage named plan-review goes, and its gates move to the stage before it; a
                       moved gate that stage already has (the same who) is kept once, and gates that differ in
                       who all stay. A gate passed after plan-review counts as passed for the gate moved from it
  alignment_covers_pr  true or false, in place of the map's option; true is refused with stops delivery, which
                       leaves no alignment gate
  parallel             true or false (true when left out), and max_parallel, 1 to 10 (3 when left out)
The map with a profile applied must pass every rule of check. check and profile list check the map and every
profile, naming each (profiles.<name>: ...); profile pick checks every profile too but, instead of refusing,
leaves the broken ones out and names them; every other command checks the map and only the profile it uses (its
--profile, or the item's), so a broken profile blocks only the items and calls that use it; next and status of a
dropped item read neither.

Commands (all but check print JSON; errors go to stderr with exit 1; nothing is guessed):
  check [--map PATH]   list every error in the map and its profiles, one per line, or print "ok: <n> roles,
                       levels 1-5, map <path>" (then ", profiles <names>" when there are any). Every other
                       command (but next and status of a dropped item) runs the same check first and refuses a
                       map with errors
  run-id ID --repo DIR print {"id"}: the id a repository's TODO item runs under in roles.py: the main checkout's
                       folder name (each character an item id may not hold made '-'), '-', the first 8 hex digits
                       of the SHA-256 of its resolved path, '-', and ID. DIR may be any folder of the repository or
                       of one of its linked worktrees: all give the main checkout's id, as config.py backlog finds
                       the same TODO.md from each; outside a git repository, DIR itself. Needs no map
  list [--level N | --class C] [--text-only] [--profile NAME] [--map PATH]
                       print one level (--class picks the level the class starts at) or, without either, every
                       level: its stages with each role's display, model, effort, and their source ("map",
                       "profile", "dispatch", or null), its gates (each with alignment, true for the level's
                       alignment gate, as next marks it), review_rounds, and after_last_round.
                       --text-only keeps, in a stage with text_only, only those roles. Both forms also print the
                       map's "options", "parallel", and "max_parallel" (true and 3 without a profile).
                       --profile: the map with that profile applied (default: as it is), and "profile" (its name)
  brief ROLE --level N --item ID [--stage S] [--var KEY=VALUE ...] [--text-only] [--profile NAME] [--dir PATH]
        [--map PATH]   print the role's brief: role, display, level, stage, model, effort, source,
                       description ("<role>: <item>"), prompt, returns, writes. The prompt is the role's file
                       with its variables filled, then the profile's tendencies, when it has any, under
                       "Standing guidance from the user, for every role:", then what the role may write, what
                       scope_check holds, and the fields of its reply: the map's returns, plus scope_check when
                       the map leaves it out (returns lists the same). --stage is needed when the role runs in
                       two stages of the level. The prompt file is read at every call. When the item has a
                       pipeline (found as the pipeline commands find it, --dir included), brief uses the profile
                       its state records, and a --profile that is not that one is refused as next refuses it
  profile list         {"profiles": [{name, only_in}], "default": true}, names sorted
  profile show NAME    {name, profile (as stored; {} for default), levels: [each level as list --level N
                       --profile NAME prints it]}; an unknown name is refused, listing the names
  profile pick [--cwd DIR]
                       {"pick", "matches", "choices", "broken"}: only profiles without errors count; broken lists
                       the others, [{name, errors}] ([] when none), and no other field names them. matches are
                       the profiles whose only_in holds DIR (default:
                       the current folder) or a folder above it, compared with ~ expanded and links resolved.
                       Inside a linked git worktree, DIR's place in the main checkout (the parent of git
                       rev-parse --git-common-dir, the same folder below it) matches too. pick is the match whose
                       matching folder is deepest, else null (none, or a tie at the same depth); choices are
                       default and every profile that is not broken
  profile try NAME < profile.json
                       check one candidate profile, a JSON object on stdin, as check would check it under NAME
                       (name rules included), and save nothing: {"ok", "errors": [...], "levels": [as profile
                       show prints them, or null when not ok]}; exit 1 when not ok
                       (each profile command also takes --map PATH)

Competing plans:
  On plan only, set rubric and judge to distinct role ids outside roles, candidates to 2 or 3 (default 2
  at level 5), and optionally candidate_models to distinct authorized alternatives. start --candidates N
  overrides the count on levels with those roles. The optional competition state holds candidates (override
  or null), gen (generation from 1), and competed (null or the published plan's gen and scope_n).
  next gives phase (rubric, plan, judge, merged or diverged), candidates, gen and saved. In phase plan each
  pending row adds candidate and same_model. Use brief --gen G --sources JSON (1 to 30 paths relative to
  the item or absolute, or HTTP links) and reply --n N --gen G. Add --candidate I to both for a planner
  and to done --fail --kind schema --role plan for its strikes; done --kind schema in a competition takes
  --gen G too. Replies stay in compete/<n>-g<G>/ until
  done plan publishes the merged reply under stages/. On divergence reopen scope. A base or scope change
  starts a new generation. relevel keeps an override inactive without plan and reopens a single author's
  plan when competition becomes required. With no pipeline, use --var and reply --check as usual.
  For a competing stage, reply never replaces a saved role or candidate. models.json records the picks at
  the first candidate save. The judge's summary adds merged (a path) or diverged (the scope conflict).
  Schema strikes append @gG to the role, or @cIgG for a planner. A planner stop includes candidate I.
  next and pipeline writes also reopen a published plan if its generation or scope reply changed.

An item's pipeline (each of these takes [--dir PATH] [--map PATH] [--profile NAME]; all but status, align, reply,
and confidence print what next prints, and all but start, status, and reply --check refuse an item with no
pipeline, saying to run start). The item runs with the profile its state records, read from the settings at every
call: one the settings no longer have is refused, and so is a --profile that is not the state's (but on start and
relevel, and but next and status of a dropped item, which read neither the map nor the profile):
  start ITEM --level N [--text-only] [--profile NAME] [--candidates N]
                       create the item's state, with the profile to run with (default when left out); refused
                       when it has one (use next, or relevel)
  next ITEM            what the item does now, from the map read at this call:
                       {"action": "run", stage, roles, panel, n, round, review_rounds, extra_rounds}: each role
                       with display, model, effort, source, and vars (the names its prompt takes from brief's
                       --var, in order); a text-only item gets the stage's text-only roles; n is the number to
                       pass to done --n; round grows with each failed review and never repeats
                       {"action": "gate", after, who, alignment}: alignment is true for the level's alignment
                       gate, false for any other; a run of a stage named <x>-review also has sent_back, how many
                       times <x> was sent back by it (0 when never)
                       {"action": "rounds-exhausted", rounds, review_rounds, extra_rounds, after_last_round}
                       {"action": "confidence", situate_n, plan_n}: in place of the level's alignment gate, or of
                       build, while confidence is due: situate is done, its latest reply is labelled, and no pass
                       is recorded for these situate and plan n (plan_n null when no plan reply is saved; both,
                       situate_n null when the latest situate reply cannot be read, which the check then names)
                       {"action": "stopped", class, stage, role, at}: a failure class holds the item (role only for
                       schema) until resume; it comes before every other action but dropped
                       {"action": "dropped", item, level, at, note, file}: the user closed the item without
                       delivering it; it comes before every other action, no map or profile is read for it, and
                       every command that changes the state refuses it
                       {"action": "finished"}
                       A run also has wait_until, a time, while a limit failure of that stage waits.
                       Each but dropped also has item, level, ignored (done stages the level no longer has), and
                       file. The
                       first stage not done runs, after any gate waiting behind a stage before it; once rounds
                       is past review_rounds + extra_rounds, with review not done, the rounds are exhausted.
                       Once build was ever done (the log says so: a failed review or a reopen of build keeps it),
                       a stage before build that the item never ran while a later stage before build is done
                       (one the map gained since, or one a relevel added) is not run, and its gates are not asked
  done ITEM STAGE [--n N] [--fail [--kind K [--role R] [--wait S]]] [--note TEXT]
                       record that STAGE, the one next says to run, has run. --n: the n of that next; refused
                       when another session recorded something since. --fail, only for review: one more failed
                       round, and everything from build on goes back, as reopen build does. --fail on a stage
                       named <x>-review: <x> and everything after it go back, as reopen <x> does, sent_back.<x>
                       grows by one, and rounds stay as they are. Logged either way. A plain done clears the
                       stage's strikes and any hold on it.
                       done review, but for a --kind failure, is refused unless every role the stage runs saved a
                       reply at this n (through reply); without --fail, also unless each of them whose returns hold
                       verdict says pass. Each role and what it holds is named. A saved file that is not one JSON
                       object is refused, naming it
                       --fail --kind K, on any stage: the stage failed for a failure class, not a verdict; it
                       spends no review round, sends no stage back, and leaves seq (next keeps the same n):
                         schema      the reply of --role R (a role the stage runs) was not the JSON asked for:
                                     the stage runs again; the second strike of that role stops the item
                         limit       a rate limit: wait --wait S seconds (1 to 3600; 60 when left out), then
                                     run the stage again (next gives wait_until); the third try stops the item
                         auth        a login or credential refusal: the item pauses until resume
                         base-moved  the base moved under the plan: back to plan, or to build where the level
                                     has no plan, as reopen does; refused on a stage before that one
  reply ITEM STAGE ROLE --n N < reply.json
                       check a role's reply, one JSON object on stdin, and save it as it came to
                       stages/<N>-<STAGE>-<ROLE>.json in the item's folder, replacing one saved for that N
                       (except competing plans). Every pipeline command but start may forget a stale alignment page
                       (below), even when the reply is then refused. Refused, under the lock and before stdin is
                       read as JSON: an N that is not the n of next (another session recorded something), a STAGE
                       next does not run, a ROLE that run does not list. Then each problem of the reply on its own
                       line, as "roles: <ROLE>: <problem>; nothing was saved": no scope_check, or one that is not
                       {"in_scope": true|false, "findings": [{"what", "class": blocking|related|unrelated,
                       "where"}]}, what and where one non-blank line of at most 400 characters each, in_scope false
                       exactly when a finding is blocking; then, for a role whose returns hold verdict, a verdict
                       that is missing or not pass or fail; then what REPLY_RULES[ROLE] finds. Prints {"file",
                       "in_scope", "blocking", "related", "unrelated"}, each class a list of {what, where}
  reply ITEM STAGE ROLE --check --level N [--text-only] < reply.json
                       the same checks of the reply with no pipeline (a go-on reviewer's): STAGE and ROLE are
                       checked against level N as brief checks them, nothing is locked or saved, and file is null
  gate ITEM AFTER --by WHO [--who WHO]
                       record that the gate next names, after AFTER, was passed. WHO is its who, refused unless
                       that role's returns declare verdict and its last saved reply (recorded in save order under
                       its stage and role by reply, verified unchanged on disk) has verdict pass; or user, who
                       passes any gate (the entry then keeps the gate's who as by and adds passed_by: user).
                       --who: the who of the gate meant, refused when next names another; required of --by user
                       when the level has more than one gate after AFTER
  drop ITEM --note TEXT
                       close the item without delivering it, on the user's word (TEXT, their reason): dropped
                       records {at, note}, logged; refused once the item is finished
  reopen ITEM STAGE [--note TEXT]
                       take a done STAGE of the level, every stage after it (and every stage the level lacks
                       that another level of the map has after STAGE), and the gates after them out of done, to
                       run again; not a failed review round. Logged. The strikes of those stages, and a
                       limit wait on one of them, go; a stop stays until resume
  resume ITEM [--note TEXT]
                       clear the hold next reports as stopped, and the strikes of its stage; the stage runs again
                       with the same n and round. Refused when nothing is stopped and during a limit wait. Logged
  relevel ITEM [--level N] [--text-only | --code] [--more-rounds N] [--profile NAME]
                       change the level, the kind of item, or the profile (done stages and gates are kept by
                       name except as described under Competing plans), or give N (1 to 5) more review rounds,
                       at most 20 in all. Give at least one option.
                       Each change is logged. A limit wait on a stage the new level has not goes, with its strikes
  status ITEM [--read-only]
                       {"item", "started": false, "file"} when the item has no pipeline (nothing is made);
                       else the state as stored, plus "started": true, "file", and "next". --read-only: the same
                       answer computed in memory, a stale alignment page forgotten in the output only; nothing
                       is locked or written
  align ITEM < page.json
                       only while next reports the alignment gate: write alignment.md and alignment.html (from
                       this mod's templates/alignment.html, every text HTML-escaped) beside pipeline.json, both
                       or neither, under the lock; record alignment in the state (with the item's level and
                       profile_hash, the sha256 of the profile's JSON with sorted keys, null for default), log it,
                       and print {"md",
                       "html", "covers": [the lines the yes covers]}. stdin is one JSON object of at most 1 MiB:
                       summary (1 to 5 lines), decisions, risks, out, validation (0 to 30 each), and covers, an
                       optional object {"push": {branch, remote}, "pr": {base}, "review": {reviewers: [1 to
                       10]}}, each key optional, pr only with push and review only with pr, refused unless the
                       map's alignment_covers_pr is true. Each entry is one non-blank line, with no line break,
                       of at most 400 characters; each name, of at most 200. Anything else is refused and nothing
                       written; another run while the gate waits replaces both files. Each inferred line of the
                       recorded confidence pass is added to risks as "Inferred, not verified: <line>"
  confidence ITEM --repo PATH [--clear ID ...] [--by user] [--note TEXT]
                       only while next says confidence: read the latest stages/<n>-situate-<role>.json and
                       <n>-plan-<role>.json, and run find_quote.py on each verified answer's quote in its path
                       under --repo (a path outside it, a folder, not found, ambiguous, or too short is unknown;
                       verified with only a link is inferred). What holds the build: every unknown answer, an id
                       used twice, an id in rests_on that no answer has, and an inferred answer some rests_on
                       names (every inferred one when the latest plan reply has no rests_on list, or there is
                       none). A clear counts only for the situate n it was given at. With nothing held: record
                       confidence, log "confidence passed", and print {item, passed: true, situate_n, plan_n,
                       answers: [{id, field, label, result, why}], inferred, next}. Else refused, one line per
                       answer ("roles: <item>: <id> (<field>) is <result>: <why>"), then the ways out: the user's
                       answer in stages/decisions.md and --clear <id> --by user --note <it>, or reopen <item>
                       situate; a refusal without --clear records nothing of the check (a stale alignment page is still
                       forgotten first, as every pipeline command forgets it). --clear (repeatable, only for ids held
                       now, else nothing is written) records each clear and logs "cleared <id> by user", then
                       checks again: what it leaves held is refused, with the clears kept
--note is one non-blank line of at most 300 characters. reopen, and done --fail, take out of done every stage after
the one reopened in the level's order as the map has it, stages the profile drops included, with their gates, and
every stage the level lacks that another level of the map has after it.
Every pipeline command but start and status --read-only (and next and status of a dropped item, which read no
map) forgets a recorded alignment page (sets it to null, writes the state, and logs
"alignment page forgotten: the profile changed", or "...: the gate is gone") when the profile's content no longer
has the hash the page recorded, or when the item's level, with the profile as it reads now, has no alignment gate
that still waits or was passed after the page was written: covers never outlive the gate they were given at;
status --read-only only leaves the page out of what it prints.

Go runs: what /jsmd orchestrate go runs, several open at once (one per chat), each kept in
<state_dir>/go/<id>.json, written as pipeline.json is; a go.json left there by an older version is one of them.
An item is in at most one open run. Every verb but open and show takes --run ID, the id open printed; every verb
but open, show and overlap prints what go show --run prints:
  go open ITEM... [--profile NAME] [--max-minutes N] [--transcript FILE]
                       start a run of these items with this profile (default when left out); its id is opened_at
                       with the colons left out, and -2, -3... when taken; refused when an item is in an open run.
                       --max-minutes N (1 or more) is the run's own limit, kept as max_minutes in its record. The
                       managing session's transcript (FILE, else Claude Code's, found by the exact
                       CLAUDE_CODE_SESSION_ID under $CLAUDE_CONFIG_DIR (default ~/.claude)/projects) is kept as
                       transcripts: [{path, at}]; none found, no transcripts key
  go transcript [--path FILE] --run ID
                       keep this session's transcript (found as open does) in transcripts, as a session that resumes
                       the run must; refused when none is found; recorded: false when it is already kept
  go add ITEM --run ID put one more item in the run; refused when the item is in an open run
  go wait --run ID     the run waits on the user from now; refused while a wait is open
  go resume --run ID   the wait on the user ends now
  go result ITEM ok|failed|dropped --run ID
                       how an item of the run ended: failed adds one to failures_in_row, ok sets it to 0, dropped
                       (the user closed it undelivered) leaves it as it is; each drops the item from parked
  go result ITEM parked --reason TEXT --run ID
                       set the item aside: parked[ITEM] is the reason (a second park replaces it), any result it
                       had is removed, and failures_in_row is left as it is
  go unpark ITEM --run ID
                       put a parked item back to work: only its parked entry goes, no result is set, and its claim
                       in builds stays; refused when the item is not parked
  go ask [ITEM] --box plan|refine|review --text TEXT --run ID
                       keep a question about ITEM, which need not be in the run yet (an item asked about before go
                       add), or about the whole run without ITEM: asks gets {n (one more than the last), item (null
                       without ITEM), box, text, asked_at, answer: null, answered_at: null}; an open question
                       changes neither stop nor waits
  go extend [--minutes N] [--reset-breaker] --run ID
                       go on past a limit, on the user's word, giving at least one of the two: --minutes makes
                       max_minutes N more than the larger of the limit now in force (the run's own, else
                       go_on.limits.max_minutes) and the minutes worked; --reset-breaker sets failures_in_row to 0
                       and leaves the minutes as they are. Asks, parked items, results and builds stay
  go answer N --text TEXT --run ID
                       keep the user's answer to question N; refused when N is unknown or already answered
  go overlap ITEM --run ID [--dir PATH] [--request PATH] [--cwd DIR] [--map PATH]
                       asked at each build start, ITEM's next being run build: may ITEM build beside the run's other
                       builds. An ITEM the run lists as parked is refused until go unpark. Prints {item, build, parallel, waits_on: [{item, files, reason}], line}. parallel is
                       false, build true, and nothing recorded, when the run's profile has parallel false or
                       max_parallel 1, or git.worktree.use (config.py git --cwd DIR, default .) is never or unset.
                       Else ITEM's own claim goes, and it waits on each item of builds with no result and not parked
                       whose next is still run build and that touches a path ITEM touches (the same path, or a folder
                       and a path in it): the files of the latest stages/<n>-plan-<role>.json (highest n, every plan
                       role saved at it) and the bullets under ## Touches in --request (default stages/request.md),
                       read at this call ("- " bullets only). An item with no path, a latest plan reply that is not
                       one JSON object, a plan files that is not a list of strings, a request it cannot read, or an
                       entry naming the whole repository waits on every such item. line is "<ITEM> waits for <Y>:
                       <reason>" for the first one, else null; with none, builds[ITEM] records {dir, request, at}. How
                       many build at once (max_parallel) is left to the caller
  go show [--run ID]   with no --run, {"runs": [...]}: every open run, oldest first, each as --run prints it;
                       with --run, {"id", "run": {items, profile, opened_at, waits: [{start, end (null while
                       open)}], failures_in_row, results: {item: ok|failed|dropped}, asks: [{n, item, box, text,
                       asked_at, answer, answered_at}], parked: {item: reason}, max_minutes (only when open gave
                       it), builds (only once overlap recorded one): {item: {dir, request, at}}, transcripts (only
                       once one is kept)}, "transcripts" (only then): [{path, at, exists}], "minutes_worked"
                       (whole minutes from opened_at to now, less every wait, an open one counted to now),
                       "waiting" (a wait is open), "stop": "minutes" past the max_minutes of the run, else
                       go_on.limits.max_minutes of the settings (240 when unset), "breaker" once failures_in_row
                       reaches go_on.limits.breaker (3 when unset), else null, "limit": {max_minutes, from: run or
                       settings}, the limit stop used and where it came from}
  go close --run ID    end the run: its file is renamed go-<id>.json in <state_dir>
A run file that is not a run's record is refused and left as it is. The clock is now, or JSMD_ROLES_NOW (a time as
2026-01-31T09:00:00Z), which only tests set.

The state is <folder>/pipeline.json and holds only what happened: version 1, item, level, text_only, rounds (failed
reviews, never lowered), extra_rounds, seq (one more at every done but a --fail with --kind), done ({stage, at,
note?}), gates ({after, by, at, passed_by?}), log ({at, what}), sent_back ({stage: times sent back by its <stage>-review}), alignment (null,
or {at, covers, level, profile_hash} once align wrote the page; a page recorded before level and profile_hash
existed reads as approved at the item's level with the default profile), profile (null for default, or a
profile's name; a state written before profiles, without the key, reads as null), confidence (null, or {at,
situate_n, plan_n, inferred} once confidence passed), and cleared ({id, situate_n, by, at, note?} for each
answer the user cleared), hold (null, or {stage, class: schema|limit|auth, at, role (schema only), until (limit
only, while it waits)}), strikes ({"schema:<stage>:<role>" or "limit:<stage>": failures in a row}), and dropped
(null, or {at, note} once drop closed the item; written only once set, so a roles.py older than drop still reads
an item with neither a drop nor a saved reply), and replies ([{order, n, stage, role, file, sha256}], in save order, written only
once a reply is saved under stages/, after which a roles.py older than it refuses the item); a state written before these reads them as null, [], null, {}, null and [].
<folder> is --dir (an existing folder, its mode left alone), else
<state_dir>/items/<id>-<8 hex of its sha256>, made 0700, with every character of the id outside [A-Za-z0-9._-]
written as -. state_dir is mods.roles.settings.state_dir, else $XDG_STATE_HOME/jsmd/roles when that is absolute,
else ~/.local/state/jsmd/roles. The file is written whole (0600, a temp file renamed over it) under a lock. A state
file that is not JSON, not version 1, another item's, with a level outside 1 to 5, a stage done twice, a gate after
a stage not done, or review done without build is refused and left as it is.

Prompt variables: brief fills these itself:
  {item} {level} {stage} {role} {display}
  {peers}              the display names of the other roles of the same stage (with --text-only, of its
                       text-only set), each once, joined with ", "; "none" when the role is alone
For a competition brief fills {request_source} from --sources, and for the judge {plans} (the ordered list
of candidate paths) and {rubric} (the criteria file).
Every other {name} in a prompt comes from --var, and brief refuses a missing or blank one, a --var the prompt does
not use, a --var given twice, and a --var for a name it fills. Substitution is one pass: a value holding {x}
stays as typed. Write a literal brace as {{ or }}. The shipped prompts take:
  every role           {request_source}  where the ask and its sources are (a ticket link, a spec path, a saved
                                         message), never the text itself
                       {rules}           the paths of the repository's rule files, or none
  dev                  {workdir}         the worktree, on the item's own branch, where the role works and commits
  reviewer, qa, ship,  {diff}            how to see the change: a commit range, a branch, or a diff file's path
  context_reviewer
  context_reviewer     {context}         the paths of the item's plan, decisions, and notes, or none
  watch                {signals}         where to look after release: dashboards, log queries, alert names
  plan_reviewer        {plan}            the path of the plan to break, never its author's reasoning
The situate role answers ask, state, people, and unknown as lists of {id, text, label}, label one of verified,
inferred, or unknown; a verified answer adds quote and path (relative to the repository), and one backed by a link
adds link. The plan role's rests_on lists {step, ids}: the situate answer ids each step depends on ([] for none).
The refine role's checks hold sense, motivation, fit, ambiguity, and blockers once each, {check, result: ok|problem,
evidence}; needs are {kind: decision|fact|prerequisite|fit, what, evidence, owner, recommendation}; constraints are
{what, evidence}; every evidence starts with cited: or ran: and says what; not_checked is a list, and no other
field is taken; it holds a verdict, pass or fail. Each check that finds a problem
has a need at least, and there are needs only when one does. Its readiness is ready with no needs, else
not-fit when a need is fit, else blocked when one is a prerequisite, else ask; its verdict is pass exactly when it
is ready.
reply refuses a situate, plan, or refine reply that breaks these.
"""

import argparse
import contextlib
import copy
import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import posixpath
import re
import stat
import subprocess
import sys
import tempfile
import urllib.parse

try:
    import fcntl
except ImportError:
    fcntl = None

MOD_DIR = Path(__file__).resolve().parents[1]
CONFIG = MOD_DIR.parents[1] / "scripts" / "config.py"
NO_HOME = 3  # config.py's exit code for a settings path of a user that does not exist
INVALID = 4  # its exit code for a settings file with errors, whose text may end in any words
# How config.py's line ends for a value or a file that is absent. Never looked for inside the line: an error of the
# file quotes its path, which may hold the words.
NO_SETTINGS = (": not set\n", ": not set; run /jsmd config git\n", ": no settings file\n")
DEFAULT_MAP = MOD_DIR / "roles.json"
CLASSES = ("trivial", "standard", "critical")
LEVELS = tuple(str(n) for n in range(1, 6))
TOP_KEYS = {"version", "classes", "options", "roles", "levels"}
OPTIONS = {"alignment_covers_pr": False}  # each known option and its value when the map leaves it out
ROLE_KEYS = {"display", "model", "effort", "prompt", "returns", "writes"}
# fields a role's reply rule needs: a map whose role of that id lacks one would brief a reply reply refuses
REQUIRED_RETURNS = {"refine": ("readiness", "checks", "needs", "constraints", "verdict", "not_checked")}
LEVEL_KEYS = {"stages", "gates", "review_rounds", "after_last_round"}
PLAN_KEYS = {"candidates", "rubric", "judge", "candidate_models"}
STAGE_KEYS = {"stage", "roles", "text_only", "panel", *PLAN_KEYS}
PLAN_INPUTS = {"request_source", "plans", "rubric"}
CANDIDATE_TEXT = (
    "Other planners work independently. Read only repository code, rule files and the listed sources. "
    "Never open, list or search neighboring files, parent folders, other item records or another planner's work. "
    "Use lists for steps, files, rests_on, risks, checks, signals and questions. "
    "Each step is an object with n (from 1 in order), title, files (non-empty list of "
    "repository paths) and check. Include every step path in files. Each risk is an object with exactly text and "
    "guarded_by (a non-empty list of step numbers). Each check, signal and question is one non-blank string."
)
GATE_KEYS = {"after", "who"}
AFTER_LAST = ("ask-user", "stop")
MAX_ROUNDS = 5  # the most scripts/go_on.py takes for limits.review_rounds
ROLE_ID = re.compile(r"[a-z][a-z0-9_-]{0,23}")  # a shape scripts/metrics.py role_of groups by
FIELD = re.compile(r"[a-z][a-z0-9_]*")
SCOPE_CHECK = "scope_check"  # the field every brief asks for, whether or not the map's returns lists it
FINDING_CLASSES = ("blocking", "related", "unrelated")
SCOPE_TEXT = (
    "Also say what you met outside what this item asks for, in the field scope_check. Each such thing is a "
    "finding, of one class: blocking when the item cannot be met without it; related when it touches the item but "
    "does not block it; unrelated for anything else. Fix none of them and do not stop for them: record each one "
    "here and still reply with the whole JSON object, because the conductor takes a blocking finding to the user. "
    "scope_check.findings is not your reply's own findings field, when it has one: a finding outside this item "
    "written only in that other field never reaches the user. "
    'The shape: "scope_check": {"in_scope": true|false, "findings": [{"what": "<one line>", "class": '
    '"blocking|related|unrelated", "where": "<one line>"}]}, what and where at most 400 characters each. where '
    "is path:line when the finding is about code, else where you saw it. findings is [] when there are none, and "
    "in_scope is false exactly when a finding is blocking.")
ITEM_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._#/-]*")
VARIABLE = re.compile(r"[a-z_]+")
FILLED = ("item", "level", "stage", "role", "display", "peers")
TOKEN = re.compile(r"\{\{|\}\}|\{([^{}]*)\}|[{}]")
PROFILE_NAME = re.compile(r"[a-z][a-z0-9-]{0,23}")
DEFAULT = "default"  # the name that means no profile: the map as it is
PROFILE_KEYS = ("only_in", "models", "tendencies", "stops", "review_rounds", "after_last_round", "plan_review",
                "alignment_covers_pr", "parallel", "max_parallel")
GROUPS = ("plan", "build", "review", "delivery")
STOPS = ("map", "alignment-and-delivery", "delivery")
FOLDER = re.compile(r"~[\\/]|/|[A-Za-z]:[\\/]")  # the start of an absolute or ~/ path, as the settings' map
TENDENCIES_MAX = 10
TENDENCY_MAX = 300
PARALLEL = {"parallel": True, "max_parallel": 3}  # what list prints when the profile leaves them out
PARALLEL_MAX = 10


class Refused(Exception):
    pass


def config_run(*args: str) -> subprocess.CompletedProcess:
    """What config.py answers. A settings path of nobody stops here, before a caller looks for NO_SETTINGS: the line
    ends in the path, which may end in them."""
    result = subprocess.run([sys.executable, str(CONFIG), *args], capture_output=True, encoding="utf-8", timeout=10,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})  # else its errors come in the locale's
    if result.returncode == NO_HOME:
        sys.exit(result.stderr.removesuffix("\n"))
    return result


def absent(result: subprocess.CompletedProcess) -> bool:
    """config.py found no such value, or no file: never a file with errors."""
    return result.returncode != INVALID and result.stderr.endswith(NO_SETTINGS)


def config_get(key: str) -> dict | None:
    """The settings value at key, None when it or the settings file is absent; any other failure stops."""
    result = config_run("get", key)
    if result.returncode == 0:
        return json.loads(result.stdout)
    if absent(result):
        return None
    error = result.stderr.strip()
    if "Traceback (most recent call last)" in error:  # config.py crashed: its last line says why, the rest is noise
        error = error.splitlines()[-1]
    sys.exit(f"roles: the settings could not be read ({key}):\n{error}")


def roles_settings() -> dict:
    found = config_get("mods.roles.settings")
    return found if isinstance(found, dict) else {}


def map_path(given: str | None, settings: dict) -> Path:
    if given is not None and not given.strip():
        raise Refused("roles: --map is empty; give the map's path or leave --map out")
    if given is None:
        if not settings.get("map"):
            return DEFAULT_MAP
        given = settings["map"]
    try:
        return Path(given).expanduser().resolve()
    except (OSError, ValueError, RuntimeError) as error:
        raise Refused(f"roles: map path {given!r} cannot be used ({error})")


def no_duplicates(pairs: list) -> dict:
    keys = [key for key, _ in pairs]
    twice = sorted({key for key in keys if keys.count(key) > 1})
    if twice:
        raise ValueError(f"key used twice: {', '.join(twice)}")
    return dict(pairs)


def load(path: Path) -> tuple[object, list[str]]:
    """The parsed map, or the error that keeps it from being read. Only a regular file is opened."""
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return None, [f"{path}: not a regular file"]
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates), []
    except FileNotFoundError:
        return None, [f"{path}: no such file"]
    except RecursionError:
        return None, [f"{path}: nested too deep"]
    except (OSError, UnicodeDecodeError) as error:
        return None, [f"{path}: cannot be read ({error})"]
    except ValueError as error:
        return None, [f"{path}: not JSON ({error})"]


def placeholders(text: str) -> tuple[list[str], list[str]]:
    """The {name} variables a prompt uses, in order and each once, and what is wrong with its braces."""
    names, problems = [], []
    for match in TOKEN.finditer(text):
        token = match.group(0)
        if token in ("{{", "}}"):
            continue
        if match.group(1) is None:
            problems.append(f"a lone {token!r}; write a literal brace as {token * 2}")
        elif not VARIABLE.fullmatch(match.group(1)):
            problems.append(f"variable {{{match.group(1)}}} is not named [a-z_]+")
        elif match.group(1) not in names:
            names.append(match.group(1))
    return names, problems


def fill(text: str, values: dict[str, str]) -> str:
    """One pass: each {name} becomes its value as typed, {{ and }} become one brace."""
    def swap(match: re.Match) -> str:
        token = match.group(0)
        return token[0] if token in ("{{", "}}") else values[match.group(1)]
    return TOKEN.sub(swap, text)


def read_prompt(base: Path, prompt: str) -> tuple[str | None, str | None]:
    """The prompt file's text, read from under the map's folder, or why it is not usable."""
    if "\0" in prompt:
        return None, "prompt path holds a NUL byte"
    if prompt.startswith(("/", "\\", "~")) or re.match(r"[A-Za-z]:", prompt) or Path(prompt).is_absolute():
        return None, f"prompt {prompt} must be a path relative to the map's folder"
    if ".." in re.split(r"[/\\]", prompt):
        return None, f"prompt {prompt} leaves the map's folder"
    try:
        path = (base / prompt).resolve()
        if not path.is_relative_to(base.resolve()):
            return None, f"prompt {prompt} leaves the map's folder"
        if not path.exists():
            return None, f"prompt file {prompt} does not exist"
        if not stat.S_ISREG(path.stat().st_mode):
            return None, f"prompt file {prompt} is not a regular file"
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError, RuntimeError) as error:  # UnicodeDecodeError is a ValueError
        return None, f"prompt file {prompt} cannot be read ({error})"
    if not text.strip():
        return None, f"prompt file {prompt} is empty"
    return text, None


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def shown(value) -> str:
    """A value for an error line: a string as it is (quoted when blank), a list or object by its kind, any
    other value as JSON writes it."""
    if isinstance(value, str):
        return repr(value) if not value.strip() else value
    if isinstance(value, (list, dict)):
        return "a list" if isinstance(value, list) else "an object"
    return json.dumps(value)


def twice(entries: list) -> list[str]:
    seen, found = [], []
    for entry in entries:
        if entry in seen and entry not in found:
            found.append(entry)
        seen.append(entry)
    return found


def check_list(at: str, value, what: str, entry_ok, entry_rule: str, empty_ok: bool) -> list[str]:
    """Errors for a list of strings: its type, emptiness, each entry against entry_ok, and repeats."""
    if not isinstance(value, list) or (not value and not empty_ok):
        return [f"{at}: must be a {'' if empty_ok else 'non-empty '}list of {what}"]
    errors = [f"{at}: entry {index} ({shown(entry)}) {entry_rule}" for index, entry in enumerate(value)
              if not (isinstance(entry, str) and entry_ok(entry))]
    return errors + [f"{at}: {entry} is listed twice" for entry in twice([e for e in value if isinstance(e, str)])]


def check_role(rid: str, role, base: Path) -> list[str]:
    at = f"roles.{rid}"
    if not ROLE_ID.fullmatch(rid):
        return [f"{at}: role id must match ^{ROLE_ID.pattern}$"]
    if rid == "user":
        return [f"{at}: 'user' names the user in gates; pick another id"]
    if not isinstance(role, dict):
        return [f"{at}: must be an object"]
    errors = [f"{at}: unknown key {key}" for key in sorted(set(role) - ROLE_KEYS)]
    if not is_text(role.get("display")):
        errors.append(f"{at}.display: must be a non-empty string")
    for key in ("model", "effort"):
        if key not in role:
            errors.append(f"{at}.{key}: missing (a string, or null to use dispatch)")
        elif role[key] is not None and not is_text(role[key]):
            errors.append(f"{at}.{key}: must be a non-empty string or null")
    errors += check_list(f"{at}.returns", role.get("returns"), "field names", FIELD.fullmatch,
                         f"is not a field name ^{FIELD.pattern}$", empty_ok=False)
    if rid in REQUIRED_RETURNS and isinstance(role.get("returns"), list) and (
            {entry for entry in role["returns"] if isinstance(entry, str)} - {SCOPE_CHECK}
            != set(REQUIRED_RETURNS[rid])):
        errors.append(f"{at}.returns: must be exactly {', '.join(REQUIRED_RETURNS[rid])}, the fields reply takes "
                      f"from {rid}")
    errors += check_list(f"{at}.writes", role.get("writes"), "what the role may write (empty: read only)",
                         lambda entry: is_text(entry) and "," not in entry and len(entry.splitlines()) == 1,
                         "must be one non-blank line with no comma", empty_ok=True)
    if not is_text(role.get("prompt")):
        errors.append(f"{at}.prompt: missing; name the role's prompt file")
        return errors
    text, problem = read_prompt(base, role["prompt"])
    if problem:
        return errors + [f"{at}.prompt: {problem}"]
    _, problems = placeholders(text)
    return errors + [f"{at}.prompt: {role['prompt']}: {problem}" for problem in problems]


def check_stage(where: str, stage: dict, roles: dict) -> tuple[list[str], list[str]]:
    """Errors for one stage's roles, text_only, and panel, and the role ids it names that exist."""
    errors = [f"{where}: unknown key {key}" for key in sorted(set(stage) - STAGE_KEYS)]
    named = stage.get("roles")
    if not isinstance(named, list) or not named:
        errors.append(f"{where}.roles: the stage names no role")
        named = []
    errors += check_list(f"{where}.roles", named, "role ids", is_text, "must be a role id", empty_ok=True)
    errors += [f"{where}.roles: no role {rid}" for rid in named if is_text(rid) and rid not in roles]
    if "text_only" in stage:
        text_only = stage["text_only"]
        errors += check_list(f"{where}.text_only", text_only, "role ids", is_text, "must be a role id",
                             empty_ok=False)
        for rid in text_only if isinstance(text_only, list) else []:
            if is_text(rid) and rid not in roles:
                errors.append(f"{where}.text_only: no role {rid}")
            elif is_text(rid) and rid not in named:
                errors.append(f"{where}.text_only: {rid} is not in the stage's roles")
    if "panel" in stage and not isinstance(stage["panel"], bool):
        errors.append(f"{where}.panel: must be true or false")
    if PLAN_KEYS.intersection(stage):
        if stage.get("stage") != "plan":
            errors.append(f"{where}: {', '.join(sorted(PLAN_KEYS.intersection(stage)))} only allowed on plan")
        elif "plan" not in named:
            errors.append(f"{where}.roles: competition needs the plan role")
        if not {"rubric", "judge"} <= stage.keys():
            errors.append(f"{where}: competition needs rubric and judge together")
        if stage.get("roles") != ["plan"]:
            errors.append(f"{where}.roles: a competing plan stage runs only the plan role")
        if "text_only" in stage and stage["text_only"] != ["plan"]:
            errors.append(f"{where}.text_only: a competing plan stage keeps the plan role for text-only items")
        for key in ("rubric", "judge"):
            rid = stage.get(key)
            if not is_text(rid) or rid not in roles:
                errors.append(f"{where}.{key}: no role {shown(rid)}")
            elif rid in named:
                errors.append(f"{where}.{key}: {rid} is in the stage's roles")
        if stage.get("rubric") == stage.get("judge"):
            errors.append(f"{where}: rubric and judge must differ")
        if "candidates" in stage and not valid_count(stage["candidates"]):
            errors.append(f"{where}.candidates: must be 2 or 3")
        if "candidate_models" in stage:
            errors += check_list(f"{where}.candidate_models", stage["candidate_models"], "model names",
                                 lambda m: not text_problem(m, NAME_MAX), "must be a model name", False)
    return errors, [rid for rid in named if is_text(rid) and rid in roles]


def reviewed_stage(name: str) -> str | None:
    """The stage a stage named <x>-review reviews, or None for any other name (review itself included)."""
    return name[:-len("-review")] if name.endswith("-review") else None


def alignment_gate(entry: dict) -> tuple[str, str] | None:
    """The level's alignment gate, as (after, who): the last gate with who user before the build stage."""
    names = [stage["stage"] for stage in entry["stages"]]
    before = [gate for name in names[:names.index("build")] for gate in entry["gates"]
              if gate["after"] == name and gate["who"] == "user"]
    return (before[-1]["after"], before[-1]["who"]) if before else None


def check_level(name: str, level, roles: dict) -> list[str]:
    at = f"levels.{name}"
    if not isinstance(level, dict):
        return [f"{at}: must be an object"]
    errors = [f"{at}: unknown key {key}" for key in sorted(set(level) - LEVEL_KEYS)]
    stages = level.get("stages")
    if not isinstance(stages, list) or not stages:
        errors.append(f"{at}.stages: the level has no stages")
        stages = []
    seen, members, build = [], {}, None  # stage names in order; stage name -> its role ids; the build stage
    for index, stage in enumerate(stages):
        where = f"{at}.stages.{index}"
        if not isinstance(stage, dict):
            errors.append(f"{where}: must be an object")
            continue
        title = stage.get("stage")
        named = is_text(title) and title not in seen
        if not is_text(title):
            errors.append(f"{where}: the stage has no name")
        elif not named:
            errors.append(f"{where}: stage {title} is used twice in the level")
        else:
            seen.append(title)
            where = f"{at}.stages.{title}"
        found, ids = check_stage(where, stage, roles)
        errors += found
        if named:
            members[title] = ids
            build = stage if title == "build" else build
    if stages and build is None:
        errors.append(f"{at}.stages: no stage named build; every level has one, naming the worker")
    elif build is not None and isinstance(build.get("roles"), list) and len(build["roles"]) > 1:
        errors.append(f"{at}.stages.build.roles: must name exactly one role, the worker")
    if "build" in seen and "review" not in seen:
        errors.append(f"{at}.stages: no stage named review; every level has one, after build")
    elif "build" in seen and seen.index("review") < seen.index("build"):
        errors.append(f"{at}.stages: review must come after build")
    competing = [stage for stage in stages if isinstance(stage, dict) and stage.get("stage") == "plan"
                 and "judge" in stage]
    if competing and ("scope" not in seen or seen.index("scope") > seen.index("plan")):
        errors.append(f"{at}.stages.plan: competing plans need a scope stage before plan, where divergence goes back")
    for index, title in enumerate(seen):
        reviewed = reviewed_stage(title)
        if reviewed is not None and reviewed not in seen[:index]:
            errors.append(f"{at}.stages.{title}: reviews stage {reviewed or '(none)'}, which the level does not "
                          f"have before it")
    for rid in members.get("build", []):
        if rid in members.get("review", []):
            errors.append(f"{at}.stages.review.roles: {rid} is the worker of the build stage and would review "
                          f"its own work")
    in_level = {rid for ids in members.values() for rid in ids}
    gates = level.get("gates")
    if not isinstance(gates, list):
        errors.append(f"{at}.gates: must be a list (empty: no gate)")
        gates = []
    for index, gate in enumerate(gates):
        where = f"{at}.gates.{index}"
        if not isinstance(gate, dict):
            errors.append(f"{where}: must be an object")
            continue
        errors += [f"{where}: unknown key {key}" for key in sorted(set(gate) - GATE_KEYS)]
        if not isinstance(gate.get("after"), str) or gate["after"] not in seen:
            errors.append(f"{where}.after: the level has no stage {shown(gate.get('after'))}")
        who = gate.get("who")
        if not isinstance(who, str) or (who != "user" and who not in roles):
            errors.append(f"{where}.who: must be user or a role id, not {who}")
        elif who != "user" and who not in in_level:
            errors.append(f"{where}.who: {who} runs in no stage of level {name}")
    if "review_rounds" not in level:
        errors.append(f"{at}.review_rounds: missing; an integer from 0 to {MAX_ROUNDS}")
    else:
        rounds = level["review_rounds"]
        if not is_int(rounds) or not 0 <= rounds <= MAX_ROUNDS:
            errors.append(f"{at}.review_rounds: must be an integer from 0 to {MAX_ROUNDS}, the range go_on.py "
                          f"takes for limits.review_rounds, not {shown(rounds)}")
    if "after_last_round" not in level:
        errors.append(f"{at}.after_last_round: missing; say what follows the last round ({' or '.join(AFTER_LAST)})")
    elif level["after_last_round"] not in AFTER_LAST:
        errors.append(f"{at}.after_last_round: must be {' or '.join(AFTER_LAST)}")
    return errors


def problems(data, base: Path) -> list[str]:
    """Every error in the map, each as '<where>: <what>'; base is the map's folder."""
    if not isinstance(data, dict):
        return ["map: must be a JSON object"]
    errors = [f"{key}: unknown top-level key" for key in sorted(set(data) - TOP_KEYS)]
    if not (is_int(data.get("version")) and data["version"] == 1):
        errors.append("version: must be 1")
    options = data.get("options", {})
    if not isinstance(options, dict):
        errors.append("options: must be an object")
    else:
        errors += [f"options.{key}: unknown option" for key in sorted(set(options) - set(OPTIONS))]
        errors += [f"options.{key}: must be true or false" for key in sorted(set(options) & set(OPTIONS))
                   if not isinstance(options[key], bool)]
    roles = data.get("roles")
    if not isinstance(roles, dict) or not roles:
        errors.append("roles: must be an object with at least one role")
        roles = {}
    for rid, role in roles.items():
        errors += check_role(rid, role, base)
    levels = data.get("levels")
    if not isinstance(levels, dict):
        errors.append("levels: must be an object with the levels 1 to 5")
        levels = {}
    errors += [f"levels.{name}: missing" for name in LEVELS if name not in levels]
    errors += [f"levels.{name}: no such level (levels are 1 to 5)" for name in levels if name not in LEVELS]
    for name in LEVELS:
        if name in levels:
            errors += check_level(name, levels[name], roles)
    seen_replies: dict[str, list[tuple[str, str]]] = {}
    for name in LEVELS:
        level = levels.get(name)
        if not isinstance(level, dict) or not isinstance(level.get("stages"), list):
            continue
        for stage in level["stages"]:
            if (not isinstance(stage, dict) or not is_text(stage.get("stage"))
                    or not isinstance(stage.get("roles"), list)):
                continue
            title = stage["stage"]
            for rid in stage["roles"]:
                if is_text(rid) and rid in roles:
                    bucket = seen_replies.setdefault(f"{title}-{rid}".casefold(), [])
                    if (title, rid) not in bucket:
                        bucket.append((title, rid))
    for pairs in seen_replies.values():
        if len(pairs) > 1:
            named = ", ".join(f"stage {stage} with role {role}" for stage, role in pairs)
            errors.append(f"levels: {named} share the reply file name {pairs[0][0]}-{pairs[0][1]}.json")
    classes = data.get("classes")
    if not isinstance(classes, dict):
        return errors + ["classes: must be an object with trivial, standard, and critical"]
    errors += [f"classes.{name}: unknown class" for name in classes if name not in CLASSES]
    starts = []
    for name in CLASSES:
        if name not in classes:
            errors.append(f"classes.{name}: missing")
        elif not is_int(classes[name]) or str(classes[name]) not in LEVELS:
            errors.append(f"classes.{name}: level {shown(classes[name])} does not exist (levels are 1 to 5)")
        else:
            starts.append(classes[name])
    if len(starts) == len(CLASSES) and not starts[0] < starts[1] < starts[2]:
        errors.append("classes: must increase, trivial < standard < critical "
                      f"({', '.join(f'{n} {classes[n]}' for n in CLASSES)})")
    return errors


def folder_ok(entry) -> bool:
    """An absolute or ~/ folder, one line, that ~ expansion can use."""
    if not is_text(entry) or "\0" in entry or LINE_BREAKS.intersection(entry) or not FOLDER.match(entry):
        return False
    try:
        Path(entry).expanduser()
    except RuntimeError:  # ~\ on a system where \ is no separator: ~ names a user that does not exist
        return False
    return True


def profile_text(entry, most: int) -> str | None:
    """Why a profile's text is not one non-blank line of at most `most` characters with no NUL, or None."""
    return "holds a NUL character" if isinstance(entry, str) and "\0" in entry else text_problem(entry, most)


def profile_shape(at: str, profile) -> list[str]:
    """What is wrong with one profile's keys and values, before it is applied to any map."""
    if not isinstance(profile, dict):
        return [f"{at}: must be an object"]
    errors = [f"{at}: unknown key {key}" for key in sorted(set(profile) - set(PROFILE_KEYS))]
    if "only_in" in profile:
        errors += check_list(f"{at}.only_in", profile["only_in"], "folders", folder_ok,
                             "must be an absolute or ~/ folder", empty_ok=True)
    if "models" in profile:
        models = profile["models"]
        if not isinstance(models, dict):
            errors.append(f"{at}.models: must be an object with {', '.join(GROUPS)}, each optional")
            models = {}
        errors += [f"{at}.models: unknown group {group}" for group in sorted(set(models) - set(GROUPS))]
        for group in (group for group in GROUPS if group in models):
            picked = models[group]
            if not isinstance(picked, dict):
                errors.append(f"{at}.models.{group}: must be an object with model and effort, each optional")
                continue
            errors += [f"{at}.models.{group}: unknown key {key}" for key in sorted(set(picked) - {"model", "effort"})]
            errors += [f"{at}.models.{group}.{key}: {problem}" for key in ("model", "effort") if key in picked
                       for problem in [profile_text(picked[key], NAME_MAX)] if problem]
    if "tendencies" in profile:
        tendencies = profile["tendencies"]
        if not isinstance(tendencies, list) or not 1 <= len(tendencies) <= TENDENCIES_MAX:
            errors.append(f"{at}.tendencies: must be a list of 1 to {TENDENCIES_MAX} lines")
        else:
            errors += [f"{at}.tendencies.{index}: {problem}" for index, entry in enumerate(tendencies)
                       for problem in [profile_text(entry, TENDENCY_MAX)] if problem]
    for key, allowed in (("stops", STOPS), ("after_last_round", AFTER_LAST)):
        if key in profile and not (isinstance(profile[key], str) and profile[key] in allowed):
            errors.append(f"{at}.{key}: must be {' or '.join(allowed)}")
    for key, lowest, highest in (("review_rounds", 0, MAX_ROUNDS), ("max_parallel", 1, PARALLEL_MAX)):
        if key in profile and not (is_int(profile[key]) and lowest <= profile[key] <= highest):
            errors.append(f"{at}.{key}: must be an integer from {lowest} to {highest}, not {shown(profile[key])}")
    errors += [f"{at}.{key}: must be true or false" for key in ("plan_review", "alignment_covers_pr", "parallel")
               if key in profile and not isinstance(profile[key], bool)]
    if profile.get("stops") == "delivery" and profile.get("alignment_covers_pr") is True:
        errors.append(f"{at}.alignment_covers_pr: true needs the alignment gate, which stops delivery removes")
    return errors


def drop_plan_review(entry: dict) -> None:
    """Take the stage named plan-review out of a level and move each gate after it to the stage before it. A moved
    gate the stage before already has, the same after and who, is kept once; gates that differ in who all stay."""
    names = [stage["stage"] for stage in entry["stages"]]
    if "plan-review" not in names:
        return
    index = names.index("plan-review")
    before = names[index - 1] if index else None
    entry["stages"] = [stage for stage in entry["stages"] if stage["stage"] != "plan-review"]
    gates = []
    for gate in entry["gates"]:
        if gate["after"] == "plan-review":
            if before is None:
                continue
            gate = {**gate, "after": before}
        if any((gate["after"], gate["who"]) == (kept["after"], kept["who"]) for kept in gates):
            continue
        gates.append(gate)
    entry["gates"] = gates


def keep_stops(entry: dict, stops: str) -> None:
    """Of the level's gates with who user, keep those the profile's stops leave to the user."""
    aligning = alignment_gate(entry) if stops == "alignment-and-delivery" else None
    entry["gates"] = [gate for gate in entry["gates"] if gate["who"] != "user" or gate["after"] == "ship"
                      or (gate["after"], gate["who"]) == aligning]


def apply_profile(data: dict, profile: dict) -> dict:
    """A new map: the checked map data as the profile changes it (data is left as it is). models are not in it:
    they change no stage, only what model and effort the roles of a group get (stage_models)."""
    data = copy.deepcopy(data)
    if "alignment_covers_pr" in profile:
        data["options"] = {**data.get("options", {}), "alignment_covers_pr": profile["alignment_covers_pr"]}
    for entry in data["levels"].values():
        if profile.get("plan_review") is False:
            drop_plan_review(entry)
        if profile.get("stops", "map") != "map":
            keep_stops(entry, profile["stops"])
        entry.update({key: profile[key] for key in ("review_rounds", "after_last_round") if key in profile})
    return data


def stage_models(entry: dict, profile: dict) -> dict[str, dict]:
    """Each stage name of a (profiled) level and the model and effort the profile gives its roles, {} for none."""
    models = profile.get("models", {})
    names = [stage["stage"] for stage in entry["stages"]]
    build, review = names.index("build"), names.index("review")

    def group(index: int) -> str | None:
        if index < build:
            return "plan"
        if index == build:
            return "build"
        return "review" if index == review else "delivery" if index > review else None
    return {name: models.get(group(index)) or {} for index, name in enumerate(names)}


def profiles_problems(profiles, data, base: Path) -> list[str]:
    """Every error in the settings' profiles; with a map that has no errors (data), also every rule of check the
    map with each profile applied breaks. Each error names its profile."""
    if not isinstance(profiles, dict):
        return ["profiles: must be an object from name to profile"]
    errors = []
    for name in sorted(profiles):
        at = f"profiles.{name if PROFILE_NAME.fullmatch(name) else json.dumps(name)}"
        if not PROFILE_NAME.fullmatch(name) or name == DEFAULT:
            errors.append(f"{at}: a name matches ^{PROFILE_NAME.pattern}$ and is not {DEFAULT}")
            continue
        found = profile_shape(at, profiles[name])
        if not found and data is not None:
            found = [f"{at}: {error}" for error in problems(apply_profile(data, profiles[name]), base)]
        errors += found
    return errors


def read_map(given: str | None, every_profile: bool = False) -> tuple[dict, Path, dict]:
    """The checked map, its path, and the settings' profiles; errors in the map stop here. every_profile: every
    profile is checked too (check and profile list); else only the profile a call uses, in use_profile (profile
    pick checks each one itself, in broken_profiles)."""
    settings = roles_settings()
    path = map_path(given, settings)
    data, errors = load(path)
    profiles = settings.get("profiles", {})
    try:
        if not errors:
            errors = problems(data, path.parent)
        if every_profile or not isinstance(profiles, dict):
            errors += profiles_problems(profiles, None if errors else data, path.parent)
    except RecursionError:
        errors = [f"{path}: nested too deep"]
    if errors:
        raise Refused("\n".join(f"roles: {error}" for error in errors))
    return data, path, profiles


def profile_name(given: str | None) -> str | None:
    """The profile a --profile names, None for default (and for none given)."""
    return None if given is None or given == DEFAULT else given


def use_profile(data: dict, profiles: dict, name: str | None, base: Path) -> tuple[dict, dict]:
    """The checked map with the profile, checked here, applied, and the profile itself; None or default: the map
    as it is and {}. base is the map's folder."""
    name = profile_name(name)
    if name is None:
        return data, {}
    if name not in profiles:
        raise Refused(f"roles: no profile {name}; the profiles: {', '.join([DEFAULT, *sorted(profiles)])}")
    errors = profiles_problems({name: profiles[name]}, data, base)
    if errors:
        raise Refused("\n".join(f"roles: {error}" for error in errors))
    return apply_profile(data, profiles[name]), profiles[name]


def profile_hash(name: str | None, profile: dict) -> str | None:
    """The sha256 of the profile's JSON with sorted keys, None for default: what an alignment page was given at."""
    if name is None:
        return None
    text = json.dumps(profile, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def class_of(data: dict, level: int) -> str | None:
    """The class with the highest starting level that is at most this level (classes strictly increase)."""
    reached = [name for name in CLASSES if data["classes"][name] <= level]
    return reached[-1] if reached else None


def pick(role: dict, dispatch: dict, risk: str | None, chosen: dict | None = None) -> tuple[dict, dict]:
    """The role's model and effort, from the profile's group (chosen), else the map, else dispatch.<class>, and
    where each came from."""
    fallback = (dispatch.get(risk) or {}) if risk else {}
    values, source = {}, {}
    for key in ("model", "effort"):
        if (chosen or {}).get(key):
            values[key], source[key] = chosen[key], "profile"
        elif role[key] is not None:
            values[key], source[key] = role[key], "map"
        elif fallback.get(key):
            values[key], source[key] = fallback[key], "dispatch"
        else:
            values[key], source[key] = None, None
    return values, source


def role_row(data, rid, dispatch, risk, chosen):
    values, source = pick(data["roles"][rid], dispatch, risk, chosen)
    return {"role": rid, "display": data["roles"][rid]["display"], **values, "source": source}


def describe_level(data: dict, level: int, risk: str | None, text_only: bool, dispatch: dict,
                   profile: dict) -> dict:
    entry = data["levels"][str(level)]
    risk = risk or class_of(data, level)
    chosen = stage_models(entry, profile)
    stages = []
    for stage in entry["stages"]:
        reduced = stage.get("text_only", stage["roles"])
        model = chosen[stage["stage"]]
        rows = [role_row(data, rid, dispatch, risk, model) for rid in (reduced if text_only else stage["roles"])]
        stages.append({"stage": stage["stage"], "roles": rows, "text_only": list(reduced),
                       "panel": stage.get("panel", False)})
        if "judge" in stage:
            stages[-1]["competition"] = {
                "candidates": stage.get("candidates"), "candidate_models": stage.get("candidate_models", []),
                **{key: role_row(data, stage[key], dispatch, risk, model) for key in ("rubric", "judge")}}
    aligning = alignment_gate(entry)
    gates = [{**gate, "alignment": (gate["after"], gate["who"]) == aligning} for gate in entry["gates"]]
    return {"level": level, "class": risk, "stages": stages, "gates": gates,
            "review_rounds": entry["review_rounds"], "after_last_round": entry["after_last_round"]}


def options_of(data: dict) -> dict:
    """Every known option of a checked map, with its default where the map leaves it out."""
    return {**OPTIONS, **data.get("options", {})}


def level_arg(value: int | None) -> int | None:
    if value is not None and str(value) not in LEVELS:
        raise Refused(f"roles: no level {value}; levels are 1 to 5")
    return value


def listed(data: dict, level: int | None, risk: str | None, text_only: bool, name: str | None,
            profile: dict) -> dict:
    """What list prints for the (profiled) map: one level, or every level when level is None. With a --profile
    (name), also its name; always how many items may run at once."""
    dispatch = config_get("dispatch") or {}
    head = {"options": options_of(data), **({"profile": profile_name(name) or DEFAULT} if name is not None else {}),
            **{key: profile.get(key, value) for key, value in PARALLEL.items()}}
    if level is None:
        return {**head, "levels": [describe_level(data, n, None, text_only, dispatch, profile) for n in range(1, 6)]}
    return {**head, **describe_level(data, level, risk, text_only, dispatch, profile)}


def command_list(args) -> dict:
    data, path, profiles = read_map(args.map)
    if args.level is not None and args.risk is not None:
        raise Refused("roles: give --level or --class, not both")
    level = level_arg(args.level)
    if args.risk is not None:
        if args.risk not in CLASSES:
            raise Refused(f"roles: no class {args.risk}; classes are {', '.join(CLASSES)}")
        level = data["classes"][args.risk]
    data, profile = use_profile(data, profiles, args.profile, path.parent)
    return listed(data, level, args.risk, args.text_only, args.profile, profile)


def parse_vars(pairs: list[str]) -> dict[str, str]:
    values = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            raise Refused(f"roles: --var {pair!r} is not KEY=VALUE")
        if key in values:
            raise Refused(f"roles: --var {key} is given twice")
        values[key] = value
    return values


def stage_members(stage, text_only=False):
    members = stage.get("text_only", stage["roles"]) if text_only else stage["roles"]
    return members + [stage[key] for key in ("rubric", "judge") if key in stage]


def peers_of(data: dict, stage: dict, role: str, text_only: bool) -> str:
    """The display names of the stage's other roles, each once, or none."""
    members = stage.get("text_only", stage["roles"]) if text_only else stage["roles"]
    if role not in members:
        return "none"
    names = dict.fromkeys(data["roles"][rid]["display"] for rid in members if rid != role)
    return ", ".join(names) or "none"


def stage_of(data: dict, level: int, role: str, name: str | None, text_only: bool) -> dict:
    """The stage of the level where the role runs: the one named, or the only one naming the role; refused when the
    level, the stage, or its text-only set does not hold the role."""
    stages = data["levels"][str(level)]["stages"]
    named = list(dict.fromkeys(rid for stage in stages for rid in stage_members(stage)))
    if role not in named:
        raise Refused(f"roles: level {level} has no role {role}; its roles: {', '.join(named)}")
    if name is not None:
        found = [stage for stage in stages if stage["stage"] == name]
        if not found:
            raise Refused(f"roles: level {level} has no stage {name}; its stages: "
                          f"{', '.join(stage['stage'] for stage in stages)}")
        if role not in stage_members(found[0]):
            raise Refused(f"roles: stage {name} of level {level} does not name {role}")
        stage = found[0]
    else:
        found = [stage for stage in stages if role in stage_members(stage)]
        if len(found) > 1:
            raise Refused(f"roles: {role} runs in more than one stage of level {level} "
                          f"({', '.join(stage['stage'] for stage in found)}); pass --stage")
        stage = found[0]
    if text_only and role not in stage_members(stage, True):
        raise Refused(f"roles: stage {stage['stage']} of level {level} leaves {role} out for text-only items")
    return stage


def returns_of(role: dict) -> list[str]:
    """The fields of the role's reply: the map's returns, then scope_check when the map leaves it out."""
    return role["returns"] + ([] if SCOPE_CHECK in role["returns"] else [SCOPE_CHECK])


def no_competition_flags(args):
    if args.gen is not None or args.candidate is not None or getattr(args, "sources", None) is not None:
        raise Refused("roles: --gen, --candidate and --sources require a competing plan pipeline")


def pending_role(args, step, stage):
    if args.gen != step["gen"]:
        raise Refused(f"roles: expected --gen {step['gen']}, got {args.gen}; nothing was saved")
    if args.role == "plan":
        if args.candidate is None or not 1 <= args.candidate <= step["candidates"]:
            raise Refused(f"roles: --candidate must be 1 to {step['candidates']}; nothing was saved")
        name = f"c{args.candidate}"
    else:
        if args.candidate is not None:
            raise Refused("roles: --candidate is only for plan; nothing was saved")
        name = next((k for k in ("rubric", "judge") if stage[k] == args.role), None)
    if name in step["saved"]:
        raise Refused(f"roles: {name} already saved for generation {args.gen}")
    for row in step["roles"]:
        if row["role"] == args.role and row.get("candidate") == args.candidate:
            return name, row
    raise Refused(f"roles: phase {step['phase']} does not run {args.role}; nothing was saved")


def folded_paths(text):
    """The text with ./ segments and repeated slashes folded, so an oddly spelled path reads as its plain form."""
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"/\.(?=/)", "", re.sub(r"/{2,}", "/", text))
    return text


def private_text(text, root):
    """Whether a text names the competition folder, a generation folder, or a rubric criterion, however spelled."""
    folded = folded_paths(urllib.parse.unquote(text))
    if str(root.parent.resolve()) in folded or re.search(r"compete/[0-9]+-g[0-9]+", folded):
        return True
    path = root / "rubric.json"
    forms = [form for c in read_reply(path)["rubric"]
             for form in (c["text"], json.dumps(c["text"])[1:-1], json.dumps(c["text"], ensure_ascii=False)[1:-1])] \
        if path.is_file() else []
    return any(form in text or form in folded for form in forms)


def private_value(value, root):
    """Whether any string of a parsed JSON value, keys included, names a competition file or criterion: by its
    decoded text, or by a path that resolves into the competition folder (a link included)."""
    if isinstance(value, str):
        return names_contest(value, root.parents[1], root, ancestors=False)
    if isinstance(value, dict):
        return any(private_value(key, root) or private_value(item, root) for key, item in value.items())
    if isinstance(value, list):
        return any(private_value(item, root) for item in value)
    return False


WRAPPERS = "\"'`()[]<>{}"
TRAILING = WRAPPERS + ".,;:!?"


def path_spellings(value):
    """Every way a text may name a path that could lead into the competition folder: the whole text, its comma or
    line separated parts, and its words, each also without wrapping quotes and brackets, trailing punctuation, or a
    path:line@sha citation; a file: URI is read as its path, any other URI skipped."""
    parts = {value}
    for separators in (r"[,;\n]+", r"[\s,;\"'`()\[\]<>]+", r"[\s,;\"'`]+"):
        parts.update(re.split(separators, value))
    seen = set()
    for raw in parts:
        pending = [raw.strip()]
        while pending:
            part = pending.pop()
            if not part or part in seen or len(seen) > 4096:
                continue
            seen.add(part)
            if part[0] in WRAPPERS:
                pending.append(part[1:].strip())
            if part[-1] in TRAILING:
                pending.append(part[:-1].strip())
            pending.append(re.sub(r"(:[0-9]+(-[0-9]+)?)?(@[0-9a-zA-Z]+)?$", "", part))
    for part in seen:
        if part.lower().startswith("file:"):
            try:
                part = urllib.parse.unquote(urllib.parse.urlparse(part).path)
            except ValueError:
                continue
        elif re.match(r"[a-zA-Z][a-zA-Z0-9+.-]+:", part):
            continue
        if part:
            yield part


def names_contest(value, folder, root, ancestors=True):
    """Whether a text points into the competition folder, however spelled: by its decoded text, or by a path that
    resolves to an existing file or folder there; with ancestors, a folder holding it counts too."""
    if private_text(value, root):
        return True
    private = root.parent.resolve()
    for part in path_spellings(value):
        bare = "/" not in part and os.sep not in part and part[0] not in ".~"
        for start in (folder, Path.cwd()):
            try:
                if bare and not (start / part).is_symlink() and not (start / part).resolve() == private:
                    continue  # a bare name reaches the competition only as a link, or as the folder itself
                path = (start / Path(part).expanduser()).resolve()
                inside = path.is_relative_to(private) and path.exists() and (ancestors or path != private)
            except (OSError, RuntimeError, ValueError):
                continue
            if inside or (ancestors and private.is_relative_to(path) and len(path.parts) > 2):
                return True
    return False


def plan_sources(raw, folder, root):
    try:
        entries = json.loads(raw or "")
    except (ValueError, RecursionError):
        raise Refused("roles: --sources needs a JSON list of references")
    if (not isinstance(entries, list) or not 1 <= len(entries) <= 30
            or any(text_problem(s, ENTRY_MAX) for s in entries)):
        raise Refused("roles: --sources needs 1 to 30 one-line strings")
    sources = []
    try:
        private = root.parent.resolve()
        notes = {(folder / "stages" / name).resolve() for name in ("notes.md", "decisions.md")}
        for ref in entries:
            if re.fullmatch(r"https?://\S+", ref):
                sources.append(ref)
                continue
            if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]+:", ref):  # a scheme, not a drive letter
                raise Refused("roles: --sources accepts only http(s) links or local paths")
            path = (folder / Path(ref).expanduser()).resolve(strict=True)
            if not path.is_file():
                raise Refused(f"roles: --sources takes files, not a folder: {ref}")
            if path.is_relative_to(private) or private.is_relative_to(path):
                raise Refused(f"roles: --sources cannot expose competition files via {ref}")
            if path in notes and private_text(path.read_text(encoding="utf-8"), root):
                raise Refused(f"roles: --sources: {ref} contains a competition path or criterion")
            sources.append(str(path))
    except (OSError, RuntimeError, ValueError) as error:
        raise Refused(f"roles: --sources: {error}")
    if len(set(sources)) != len(sources):
        raise Refused("roles: --sources must be distinct")
    return sources


def command_brief(args) -> dict:
    data, path, profiles = read_map(args.map)
    if level_arg(args.level) is None:
        raise Refused("roles: brief needs --level")
    if not ITEM_ID.fullmatch(args.item):
        raise Refused(f"roles: {args.item!r} is not an item id")
    folder = item_folder(args.item, args.dir, create=False)
    state = read_state(folder, args.item)
    raw = data
    if state is not None:  # the item runs with the profile its state records
        data, profile = item_profile(args, data, profiles, state, path.parent)
    else:
        data, profile = use_profile(data, profiles, args.profile, path.parent)
    given = parse_vars(args.var)
    stage = stage_of(data, args.level, args.role, args.stage, args.text_only)
    extra, filled, pending = {}, {}, None
    if state and stage["stage"] == "plan" and planners(data["levels"][str(state["level"])], state) > 1:
        if state["level"] != args.level:
            raise Refused(f"roles: expected --level {state['level']}")
        step = next_step(data, raw, path.parent, state, folder, profile)
        if "phase" not in step:
            raise Refused("roles: no plan competition is running now")
        name, pending = pending_role(args, step, stage)
        root = contest_folder(folder, step)
        if contest_scope_moved(data, state, folder):
            raise Refused("roles: the scope changed since this generation began; run next, which starts a new one")
        for key, value in given.items():
            if names_contest(value, folder, root):
                raise Refused(f"roles: --var {key} points into the competition files; give project files only")
        extra["sources"] = plan_sources(args.sources, folder, root)
        filled["request_source"] = json.dumps(extra["sources"], ensure_ascii=False)
        if name == "judge":
            plans = [str(root / f"c{i}.json") for i in range(1, step["candidates"] + 1)]
            filled.update(plans=json.dumps(plans, ensure_ascii=False), rubric=str(root / "rubric.json"))
    else:
        no_competition_flags(args)
        if state and args.role in (stage.get("rubric"), stage.get("judge")):
            raise Refused("roles: this plan runs one planner")
    role = data["roles"][args.role]
    text, problem = read_prompt(path.parent, role["prompt"])
    if problem:
        raise Refused(f"roles: roles.{args.role}.prompt: {problem}")
    used, _ = placeholders(text)
    automatic = set(FILLED) | (PLAN_INPUTS if pending else set())
    errors = [f"roles: --var {key} is filled by brief itself; drop it" for key in given if key in automatic]
    errors += [f"roles: --var {key} is not used by {role['prompt']}" for key in given
               if key not in automatic and key not in used]
    missing = [name for name in used if name not in FILLED and not (filled.get(name) or given.get(name, "")).strip()]
    if missing:
        errors.append(f"roles: {role['prompt']} needs --var for: {', '.join(missing)} (an empty or blank value "
                      f"is missing)")
    if errors:
        raise Refused("\n".join(errors))
    values = {**given, **filled, "item": args.item, "level": str(args.level), "stage": stage["stage"],
              "role": args.role,
              "display": role["display"], "peers": peers_of(data, stage, args.role, args.text_only)}
    writes = (f"You may write: {', '.join(role['writes'])}. Nothing else." if role["writes"]
              else "Read only: change nothing.")
    returns = returns_of(role)
    reply = f"Reply with one JSON object with exactly these fields and nothing else: {', '.join(returns)}."
    guidance = "".join(f"\n- {line}" for line in profile.get("tendencies", []))
    guidance = f"Standing guidance from the user, for every role:{guidance}\n\n" if guidance else ""
    chosen = stage_models(data["levels"][str(args.level)], profile)[stage["stage"]]
    description = f"{args.role}: {args.item}"
    body = fill(text, values).rstrip()
    if pending:
        picked = {k: v for k, v in pending.items() if k not in ("role", "display", "vars", "source")}
        source = pending["source"]
        if args.candidate:
            description += f" #{args.candidate}"
            body += f"\n\n{CANDIDATE_TEXT}"
    else:
        picked, source = pick(role, config_get("dispatch") or {}, class_of(data, args.level), chosen)
    prompt = f"{body}\n\n{guidance}{writes}\n\n{SCOPE_TEXT}\n\n{reply}\n"
    if args.candidate and private_text(prompt, root):
        raise Refused("roles: candidate brief contains a competition path or criterion")
    if pending and not (root / "scope.json").is_file():  # the scope this generation's briefs are written on
        make_folder(root, "the competition folder")
        write_pair(root, {"scope.json": json.dumps(scope_print(folder, data["levels"][str(state["level"])])) + "\n"})
    return {"role": args.role, "display": role["display"], "level": args.level, "stage": stage["stage"], **picked,
            "source": source, "description": description, **extra,
            "prompt": prompt, "returns": returns, "writes": role["writes"]}


# An item's pipeline state: only what happened to it. What comes next is computed from the map at every call.

STATE_FILE = "pipeline.json"
LOCK_FILE = ".pipeline.lock"
STATE_KEYS = {"version", "item", "level", "text_only", "rounds", "extra_rounds", "seq", "done", "gates", "log",
              "sent_back", "alignment", "profile", "confidence", "cleared", "hold", "strikes", "dropped", "competition",
              "replies"}
# keys a state written before them lacks, and what that state reads as (a copy of it: no two states share a list)
LATER_KEYS = {"profile": None, "confidence": None, "cleared": [], "hold": None, "strikes": {}, "dropped": None,
              "replies": []}
ENTRY_KEYS = {"done": ({"stage", "at"}, {"note"}), "gates": ({"after", "by", "at"}, {"passed_by"}),
              "log": ({"at", "what"}, set())}
NOTE_MAX = 300
MAX_EXTRA_ROUNDS = 20  # the most review rounds relevel --more-rounds may add, in all
KINDS = ("schema", "limit", "auth", "base-moved")  # the failure classes done --fail --kind takes
HOLDS = ("schema", "limit", "auth")  # the classes that can hold an item
LIMIT_WAIT = 60  # seconds a limit failure waits when --wait is left out
LIMIT_TRIES = 3  # the limit failure that stops the item
WAIT_MAX = 3600  # the longest --wait: past an hour, the item waits on the user instead


TIME = "%Y-%m-%dT%H:%M:%SZ"
CLOCK = "JSMD_ROLES_NOW"  # a fixed now, which only tests set


def moment(text: str) -> datetime.datetime:
    """A time as now() writes it; ValueError otherwise."""
    return datetime.datetime.strptime(text, TIME).replace(tzinfo=datetime.timezone.utc)


def now() -> str:
    fixed = os.environ.get(CLOCK)
    if fixed:
        try:
            moment(fixed)
        except ValueError:
            raise Refused(f"roles: {CLOCK} {fixed!r} is not a time as 2026-01-31T09:00:00Z")
        return fixed
    return datetime.datetime.now(datetime.timezone.utc).strftime(TIME)


def slug(item: str) -> str:
    """The item's folder name: its safe characters, then 8 hex of its sha256, so ids that differ only in a
    replaced character never share a folder."""
    return re.sub(r"[^A-Za-z0-9._-]", "-", item) + "-" + hashlib.sha256(item.encode("utf-8")).hexdigest()[:8]


def state_dir() -> Path:
    """mods.roles.settings.state_dir, else $XDG_STATE_HOME/jsmd/roles (when absolute), else ~/.local/state/."""
    given = (config_get("mods.roles.settings") or {}).get("state_dir")
    if given:
        try:
            path = Path(given).expanduser()
        except RuntimeError as error:
            raise Refused(f"roles: state_dir {given} cannot be used ({error})")
        if not path.is_absolute():
            raise Refused(f"roles: state_dir {given} is not an absolute path")
        return path
    xdg = os.environ.get("XDG_STATE_HOME", "")
    base = Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".local" / "state"
    return base / "jsmd" / "roles"


def item_folder(item: str, given: str | None, create: bool) -> Path:
    """The folder of the item's pipeline.json. A --dir folder must exist and keeps its mode; a folder this call
    makes under state_dir is 0700, and one another call made meanwhile is left as it is."""
    if not ITEM_ID.fullmatch(item):
        raise Refused(f"roles: {item!r} is not an item id")
    if given is not None:
        if not given.strip():
            raise Refused("roles: --dir is empty; give the item's folder or leave --dir out")
        try:
            folder = Path(given).expanduser()
        except (RuntimeError, UnicodeError):  # `~user` with no such user; UnicodeError: a name no user can have
            raise Refused(f"roles: --dir: no home folder for {given!r}") from None
        if not folder.is_dir():
            raise Refused(f"roles: --dir {given} is not an existing folder")
        return folder
    folder = state_dir() / "items" / slug(item)
    if create:
        make_folder(folder, "the item's folder")
    return folder


def make_folder(folder: Path, what: str) -> None:
    """Make the folder and each missing parent 0700; one another call made meanwhile is left as it is."""
    missing = [part for part in (folder, *folder.parents) if not part.exists()]
    try:
        for part in reversed(missing):
            try:
                part.mkdir(mode=0o700)
            except FileExistsError:
                continue
            os.chmod(part, 0o700)
    except OSError as error:
        raise Refused(f"roles: cannot make {what} {folder} ({error})")


@contextlib.contextmanager
def state_lock(folder: Path, name: str = LOCK_FILE):
    """Hold <folder>/.pipeline.lock (or name) while a command reads, changes, and writes the state. The system
    frees it when a call dies. Where Python has no fcntl, as on Windows, it does not lock."""
    handle = os.open(folder / name, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def valid_count(n):
    return is_int(n) and n in (2, 3)


def competition_problems(value):
    if not isinstance(value, dict) or set(value) != {"candidates", "gen", "competed"}:
        return ["competition must hold candidates, gen and competed"]
    if value["candidates"] is not None and not valid_count(value["candidates"]):
        return ["competition.candidates must be null, 2 or 3"]
    if not is_int(value["gen"]) or value["gen"] < 1:
        return ["competition.gen must be a positive integer"]
    done = value["competed"]
    if done is not None:
        if not isinstance(done, dict) or set(done) not in ({"gen", "scope_n"}, {"gen", "scope_n", "scope_sha"}):
            return ["competition.competed must be null or hold gen, scope_n and scope_sha"]
        for key in ("gen", "scope_n"):
            if key == "scope_n" and done[key] is None:
                continue
            if not is_int(done[key]) or done[key] < 1:
                return [f"competition.competed.{key} must be a positive integer"]
        if done.get("scope_sha") is not None and not (isinstance(done["scope_sha"], str)
                                                  and re.fullmatch(r"[0-9a-f]{64}", done["scope_sha"])):
            return ["competition.competed.scope_sha must be null or a sha256 hex digest"]
    return []


def plan_stage(entry):
    return next((s for s in entry["stages"] if s["stage"] == "plan"), None)


def planners(entry, state):
    stage = plan_stage(entry)
    if not stage:
        return 0
    if "judge" not in stage:
        return 1
    return state.get("competition", {}).get("candidates") or stage.get("candidates", 1)


def generation(state):
    return state.get("competition", {}).get("gen", 1)


def new_generation(state, why):
    gen = generation(state) + 1
    state["competition"] = {"gen": gen, "candidates": state.get("competition", {}).get("candidates"),
                            "competed": None}
    forget_holds(state, {"plan"})
    log(state, f"plan generation {gen}: {why}")


def scope_number(folder, entry):
    latest = latest_replies(folder, entry, "scope")
    return latest[0] if latest else None


def scope_digest(folder, entry):
    """A digest of the latest scope replies' files, so a reply replaced at the same n counts as a change."""
    n = scope_number(folder, entry)
    if n is None:
        return None
    digest = hashlib.sha256()
    for role in stage_roles(entry, "scope") or []:
        path = reply_file(folder, n, "scope", role)
        if path.is_file():
            digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def scope_print(folder, entry):
    return {"scope_n": scope_number(folder, entry), "scope_sha": scope_digest(folder, entry)}


def contest_scope_moved(data, state, folder):
    """Whether the competition under way began on scope replies that changed since (a new or replaced reply)."""
    if "competition" not in state and planners(data["levels"][str(state["level"])], state) < 2:
        return False
    root = folder.resolve() / "compete" / f"{state['seq'] + 1}-g{generation(state)}"
    path = root / "scope.json"
    if not path.is_file():  # a generation begun with no record of its scope (lost, or never kept) is not trusted
        return root.is_dir()
    try:
        began = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return began != scope_print(folder, data["levels"][str(state["level"])])


def stale_plan(data, state, folder):
    competed = state.get("competition", {}).get("competed")
    if not competed or not any(d["stage"] == "plan" for d in state["done"]):
        return False
    entry = data["levels"][str(state["level"])]
    return (competed["gen"] != generation(state) or
            ("scope" in stage_names(entry)
             and {k: competed[k] for k in competed if k != "gen"}
             != {k: v for k, v in scope_print(folder, entry).items() if k in competed}))


def invalidate_plan(data, raw, state, why):
    full = full_names(raw, state["level"])
    if "plan" not in full:
        # The level may omit planning altogether. Use the same cross-level dependency rule as reopen.
        full = ["plan", *full[full.index("build"):]]
    reopen_from(state, full, "plan", raw)
    drop_stale_alignment(data, raw, state)
    log(state, f"plan reopened: {why}")


def refresh_state(data, raw, state, profile, folder):
    stale = stale_plan(data, state, folder)
    if stale:
        invalidate_plan(data, raw, state, "scope or generation changed")
    elif contest_scope_moved(data, state, folder):
        new_generation(state, "the scope changed during the competition")
        stale = True
    return forget_stale_alignment(data, raw, state, profile) or stale


def state_problems(state, item: str) -> list[str]:
    """What is wrong with a parsed state file for this item; empty when it can be used."""
    if not isinstance(state, dict):
        return ["not a JSON object"]
    errors = [f"unknown key {key}" for key in sorted(set(state) - STATE_KEYS)]
    errors += [f"{key} is missing" for key in sorted(STATE_KEYS - set(state) - set(LATER_KEYS) - {"competition"})]
    if errors:
        return errors
    if not (is_int(state["version"]) and state["version"] == 1):
        return [f"version {shown(state['version'])} is not 1"]
    if state["item"] != item:
        return [f"it is the state of {shown(state['item'])}, not of {item}"]
    if not (is_int(state["level"]) and str(state["level"]) in LEVELS):
        return [f"level {shown(state['level'])} is not one of 1 to 5"]
    if "competition" in state:
        errors += competition_problems(state["competition"])
    if not isinstance(state["text_only"], bool):
        errors.append("text_only is not true or false")
    for key in ("rounds", "seq"):
        if not (is_int(state[key]) and state[key] >= 0):
            errors.append(f"{key} {shown(state[key])} is not an integer of 0 or more")
    if not (is_int(state["extra_rounds"]) and 0 <= state["extra_rounds"] <= MAX_EXTRA_ROUNDS):
        errors.append(f"extra_rounds {shown(state['extra_rounds'])} is not an integer from 0 to {MAX_EXTRA_ROUNDS}")
    for key, (required, optional) in ENTRY_KEYS.items():
        if not isinstance(state[key], list):
            errors.append(f"{key} is not a list")
            continue
        for index, entry in enumerate(state[key]):
            if not isinstance(entry, dict) or not required <= set(entry) <= required | optional:
                errors.append(f"{key}.{index} must be an object with {', '.join(sorted(required))}"
                              + (f" and optionally {', '.join(sorted(optional))}" if optional else ""))
            elif not all(is_text(entry[field]) for field in entry):
                errors.append(f"{key}.{index}: every field must be a non-empty string")
    if errors:
        return errors
    stages = [entry["stage"] for entry in state["done"]]
    errors += [f"done holds stage {name} twice" for name in twice(stages)]
    passed = [(entry["after"], entry["by"]) for entry in state["gates"]]
    errors += [f"gates holds the gate after {after} by {by} twice" for after, by in twice(passed)]
    errors += [f"gates holds a gate after {after}, which is not done" for after, _ in passed if after not in stages]
    if "review" in stages and "build" not in stages:
        errors.append("done holds review without build")
    named = state.get("profile")
    if named is not None and not (isinstance(named, str) and PROFILE_NAME.fullmatch(named) and named != DEFAULT):
        errors.append(f"profile {shown(named)} is neither null nor a profile name")
    return (errors + sent_back_problems(state["sent_back"]) + alignment_problems(state["alignment"])
            + confidence_problems(state.get("confidence")) + cleared_problems(state.get("cleared", []))
            + hold_problems(state.get("hold")) + strikes_problems(state.get("strikes", {}))
            + dropped_problems(state.get("dropped")) + replies_problems(state.get("replies", [])))


def is_moment(value) -> bool:
    try:
        moment(value)
    except (TypeError, ValueError):
        return False
    return True


def hold_problems(value) -> list[str]:
    """What is wrong with a hold: null, or {stage, class, at, role (schema only), until (limit only)}."""
    if value is None:
        return []
    if not isinstance(value, dict) or not {"stage", "class", "at"} <= set(value) <= {
            "stage", "class", "at", "role", "until", "candidate"}:
        return ["hold is neither null nor an object with stage, class and at, and optionally role or until"]
    if value["class"] not in HOLDS:
        return [f"hold.class {shown(value['class'])} is not one of {', '.join(HOLDS)}"]
    errors = [] if is_text(value["stage"]) else ["hold.stage must be a non-empty string"]
    errors += [f"hold.{key} {shown(value[key])} is not a time as 2026-01-31T09:00:00Z" for key in ("at", "until")
               if key in value and not is_moment(value[key])]
    if ("role" in value) != (value["class"] == "schema") or ("role" in value and not is_text(value["role"])):
        errors.append("hold.role is needed with class schema, and only with it")
    if "candidate" in value and (value["class"] != "schema" or not is_int(value["candidate"])
                                 or not 1 <= value["candidate"] <= 3):
        errors.append("hold.candidate must be 1 to 3 with class schema")
    if "until" in value and value["class"] != "limit":
        errors.append("hold.until is only for class limit")
    return errors


def dropped_problems(value) -> list[str]:
    """What is wrong with dropped: null, or {at, note}, note one non-blank line of at most NOTE_MAX characters."""
    if value is None:
        return []
    if not isinstance(value, dict) or set(value) != {"at", "note"}:
        return ["dropped is neither null nor an object with at and note"]
    errors = [] if is_moment(value["at"]) else [
        f"dropped.at {shown(value['at'])} is not a time as 2026-01-31T09:00:00Z"]
    if problem := text_problem(value["note"], NOTE_MAX):
        errors.append(f"dropped.note {problem}")
    return errors


REPLY_ENTRY_KEYS = {"order", "n", "stage", "role", "file", "sha256"}


def replies_problems(value) -> list[str]:
    """What is wrong with recorded saved replies: a list of {order, n, stage, role, file, sha256} with strictly
    increasing order, positive n, a stage name, a role id, unique plain .json file names, and sha256 hex digests."""
    if not isinstance(value, list):
        return ["replies must be a list"]
    errors, seen_files, last_order = [], set(), 0
    for index, entry in enumerate(value):
        if not isinstance(entry, dict) or set(entry) != REPLY_ENTRY_KEYS:
            errors.append(f"replies.{index} must be an object with {', '.join(sorted(REPLY_ENTRY_KEYS))}")
            continue
        order, n = entry["order"], entry["n"]
        if not (is_int(order) and order >= 1):
            errors.append(f"replies.{index}.order {shown(order)} is not an integer of 1 or more")
        elif order <= last_order:
            errors.append(f"replies.{index}.order {order} must be greater than {last_order}")
        else:
            last_order = order
        if not (is_int(n) and n >= 1):
            errors.append(f"replies.{index}.n {shown(n)} is not an integer of 1 or more")
        if not is_text(entry["stage"]):
            errors.append(f"replies.{index}.stage must be a non-empty string")
        if not (isinstance(entry["role"], str) and ROLE_ID.fullmatch(entry["role"])):
            errors.append(f"replies.{index}.role {shown(entry['role'])} is not a role id")
        name = entry["file"]
        if (not is_text(name) or "/" in name or "\\" in name or name in (".", "..") or not name.endswith(".json")):
            errors.append(f"replies.{index}.file {shown(name)} is not a stages reply file name")
        elif name.casefold() in seen_files:
            errors.append(f"replies holds file {name} twice")
        else:
            seen_files.add(name.casefold())
        if not (isinstance(entry["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])):
            errors.append(f"replies.{index}.sha256 {shown(entry['sha256'])} is not a sha256 hex digest")
    return errors


def strike_stage(key: str) -> str | None:
    """The stage a strikes key counts for: schema:<stage>:<role> or limit:<stage>; None for any other key."""
    if key.startswith("limit:") and key != "limit:":
        return key.removeprefix("limit:")
    stage, _, role = key.removeprefix("schema:").rpartition(":")
    if stage == "plan":
        role = re.sub(r"@(?:c[1-3])?g[1-9][0-9]*$", "", role)
    return stage if key.startswith("schema:") and stage and ROLE_ID.fullmatch(role) else None


def strikes_problems(value) -> list[str]:
    if not isinstance(value, dict):
        return ["strikes is not an object of failure counts"]
    errors = [f"strikes.{key} is neither schema:<stage>:<role> nor limit:<stage>" for key in value
              if strike_stage(key) is None]
    return errors + [f"strikes.{key}: {shown(count)} is not an integer of 1 or more" for key, count in value.items()
                     if not (is_int(count) and count >= 1)]


def sent_back_problems(value) -> list[str]:
    if not isinstance(value, dict):
        return ["sent_back is not an object of stage names to counts"]
    return [f"sent_back.{shown(stage)}: {shown(count)} is not an integer of 1 or more" for stage, count in value.items()
            if not is_text(stage) or not (is_int(count) and count >= 1)]


def alignment_problems(value) -> list[str]:
    if value is None:
        return []
    if (not isinstance(value, dict) or not {"at", "covers"} <= set(value) <= {"at", "covers", "level", "profile_hash"}
            or not is_text(value["at"])):
        return ["alignment is neither null nor an object with at and covers, and optionally level and profile_hash"]
    errors = [f"alignment.{problem}" for problem in covers_problems(value["covers"])]
    if "level" in value and not (is_int(value["level"]) and str(value["level"]) in LEVELS):
        errors.append(f"alignment.level {shown(value['level'])} is not one of 1 to 5")
    found = value.get("profile_hash")
    if found is not None and not (isinstance(found, str) and re.fullmatch(r"[0-9a-f]{64}", found)):
        errors.append(f"alignment.profile_hash {shown(found)} is neither null nor a sha256 in hex")
    return errors


def confidence_problems(value) -> list[str]:
    """What is wrong with a recorded confidence pass: null, or {at, situate_n, plan_n (null when no plan reply was
    saved), inferred (one-line texts of at most ENTRY_MAX)}."""
    if value is None:
        return []
    keys = {"at", "situate_n", "plan_n", "inferred"}
    if not isinstance(value, dict) or set(value) != keys:
        return ["confidence is neither null nor an object with at, inferred, plan_n and situate_n"]
    errors = [] if is_text(value["at"]) else ["confidence.at must be a non-empty string"]
    if not (is_int(value["situate_n"]) and value["situate_n"] >= 1):
        errors.append(f"confidence.situate_n {shown(value['situate_n'])} is not an integer of 1 or more")
    if value["plan_n"] is not None and not (is_int(value["plan_n"]) and value["plan_n"] >= 1):
        errors.append(f"confidence.plan_n {shown(value['plan_n'])} is neither null nor an integer of 1 or more")
    if not isinstance(value["inferred"], list):
        return errors + ["confidence.inferred must be a list"]
    return errors + [f"confidence.inferred.{index} {problem}" for index, line in enumerate(value["inferred"])
                     if (problem := text_problem(line, ENTRY_MAX))]


def cleared_problems(value) -> list[str]:
    """What is wrong with the answers the user cleared: a list of {id, situate_n, by, at, note?}."""
    if not isinstance(value, list):
        return ["cleared is not a list"]
    errors = []
    for index, entry in enumerate(value):
        if not isinstance(entry, dict) or not {"id", "situate_n", "by", "at"} <= set(entry) <= {
                "id", "situate_n", "by", "at", "note"}:
            errors.append(f"cleared.{index} must be an object with at, by, id, situate_n and optionally note")
            continue
        if not (is_int(entry["situate_n"]) and entry["situate_n"] >= 1):
            errors.append(f"cleared.{index}.situate_n {shown(entry['situate_n'])} is not an integer of 1 or more")
        errors += [f"cleared.{index}.{key} must be a non-empty string" for key in ("id", "by", "at", "note")
                   if key in entry and not is_text(entry[key])]
    return errors


def read_state(folder: Path, item: str) -> dict | None:
    """The item's checked state, or None when it has none. A file that cannot be used stops here, untouched."""
    path = folder / STATE_FILE
    data, errors = load(path)
    if errors and errors[0] == f"{path}: no such file":
        return None
    if errors:
        raise Refused(f"roles: {errors[0]}; the file is left as it is")
    try:
        found = state_problems(data, item)
    except RecursionError:
        found = ["nested too deep"]
    if found:
        raise Refused("\n".join(f"roles: {path}: {error}; the file is left as it is" for error in found))
    for key, value in LATER_KEYS.items():
        data.setdefault(key, copy.deepcopy(value))
    return data


def write_state(folder: Path, state: dict, name: str = STATE_FILE) -> None:
    """Write pipeline.json (or name) whole: a 0600 temp file in the same folder, then a rename over the old one."""
    handle, temp = tempfile.mkstemp(prefix=f".{Path(name).stem}.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            kept = {key: value for key, value in state.items()
                    if (key != "dropped" or value is not None) and (key != "replies" or value)}
            stream.write(json.dumps(kept, indent=2, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, 0o600)
        os.replace(temp, folder / name)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


def needs_from_var(data: dict, base: Path, rid: str) -> list[str]:
    """The names a role's prompt takes from --var, in the order it uses them."""
    text, problem = read_prompt(base, data["roles"][rid]["prompt"])
    if problem:
        raise Refused(f"roles: roles.{rid}.prompt: {problem}")
    return [name for name in placeholders(text)[0] if name not in FILLED]


def stage_names(entry: dict) -> list[str]:
    return [stage["stage"] for stage in entry["stages"]]


def full_names(raw: dict, level: int) -> list[str]:
    """The level's stages in order as the map has them, before any profile drops one."""
    return stage_names(raw["levels"][str(level)])


def passed_gates(state: dict, names: list[str], full: list[str]) -> dict[tuple[str, str], str]:
    """Each gate the state records as passed, as (after, who), and when. One passed after a stage the profile
    drops (in full but not in names) counts for the gate moved from it: after the last stage before it still kept."""
    found = {}
    for entry in state["gates"]:
        after = entry["after"]
        if after not in names and after in full:
            kept = [name for name in full[:full.index(after)] if name in names]
            after = kept[-1] if kept else after
        key = (after, entry["by"])
        found[key] = max(found.get(key, entry["at"]), entry["at"])
    return found


def dropped_step(state: dict, folder: Path) -> dict:
    """What next prints for a dropped item: no map or profile is read for it."""
    return {"action": "dropped", "item": state["item"], "level": state["level"], "at": state["dropped"]["at"],
            "note": state["dropped"]["note"], "file": str(folder / STATE_FILE)}


def contest_folder(folder, step):
    return folder.resolve() / "compete" / f"{step['n']}-g{step['gen']}"


def candidate_rows(row, stage, count):
    own = [row["model"]] if row["model"] else []
    others = [] if row["source"]["model"] == "profile" else stage.get("candidate_models", [])
    pool = list(dict.fromkeys(own + others)) or [None]
    models = [pool[i % len(pool)] for i in range(count)]
    for i, model in enumerate(models, 1):
        source = row["source"] if model == row["model"] else {**row["source"], "model": "candidates"}
        yield {**row, "candidate": i, "model": model, "source": source, "same_model": models.count(model) > 1}


def competition_step(folder, state, stage, count, row):
    gen = generation(state)
    root = contest_folder(folder, {"n": state["seq"] + 1, "gen": gen})
    candidates = [f"c{i}" for i in range(1, count + 1)]
    saved = [s for s in ("rubric", *candidates, "judge") if (root / f"{s}.json").is_file()]
    extra = {"gen": gen, "candidates": count, "saved": saved}
    if "rubric" not in saved:
        return [row(stage["rubric"])], dict(extra, phase="rubric")
    if any(c not in saved for c in candidates):
        rows = candidate_rows(row("plan"), stage, count)
        return [r for r in rows if f"c{r['candidate']}" not in saved], dict(extra, phase="plan")
    if "judge" not in saved:
        return [row(stage["judge"])], dict(extra, phase="judge")
    verdict = read_reply(root / "judge.json")
    if not verdict["combinable"]:
        return [], dict(extra, phase="diverged", divergence=verdict["divergence"])
    return [], dict(extra, phase="merged")


def next_step(data: dict, raw: dict, base: Path, state: dict, folder: Path, profile: dict) -> dict:
    """What the item does now, from the map as it is with the item's profile applied (data), the map without it
    (raw), and that profile: run a stage, pass a gate, ask past the last review round, or nothing left. base is
    the map's folder."""
    level = state["level"]
    entry = data["levels"][str(level)]
    stages = entry["stages"]
    names = stage_names(entry)
    done = {item["stage"] for item in state["done"]}
    built = any(line["what"] == "done build" or line["what"].startswith("done build: ") for line in state["log"])
    if built:  # once built, a stage before build that a later one ran past (one the map gained since)
        before = names[:names.index("build")]
        done |= {name for index, name in enumerate(before) if any(later in done for later in before[index + 1:])}
    passed = passed_gates(state, names, full_names(raw, level))
    head = {"item": state["item"], "level": level}
    rounds = {"review_rounds": entry["review_rounds"], "extra_rounds": state["extra_rounds"]}
    tail = {"ignored": [item["stage"] for item in state["done"] if item["stage"] not in names],
            "file": str(folder / STATE_FILE)}
    ran = {item["stage"] for item in state["done"]}
    waiting = [gate for name in names for gate in entry["gates"]
               if gate["after"] == name and (gate["after"], gate["who"]) not in passed
               and (name in ran or name not in done)]
    aligning = alignment_gate(entry)
    chosen = stage_models(entry, profile)
    if state["dropped"] is not None:  # a dropped item does nothing more
        return dropped_step(state, folder)
    hold = state["hold"]  # a stop comes before every other action, the confidence check included
    if hold is not None and "until" not in hold:
        return {"action": "stopped", **head, "class": hold["class"], "stage": hold["stage"],
                **{k: hold[k] for k in ("role", "candidate", "at") if k in hold}, **tail}

    def gate(found: dict) -> dict:
        return {"action": "gate", **head, "after": found["after"], "who": found["who"],
                "alignment": (found["after"], found["who"]) == aligning, **tail}

    def checking() -> dict | None:
        """The confidence check, when it is due; asked only at the alignment gate and at build."""
        due = confidence_due(entry, state, folder)
        return None if due is None else {"action": "confidence", **head, "situate_n": due[0], "plan_n": due[1],
                                         **tail}
    for index, stage in enumerate(stages):
        if stage["stage"] in done:
            continue
        before = [gate for gate in waiting if names.index(gate["after"]) < index]
        if before:
            if (before[0]["after"], before[0]["who"]) == aligning and (check := checking()) is not None:
                return check
            return gate(before[0])
        if state["rounds"] > entry["review_rounds"] + state["extra_rounds"] and "review" not in done:
            return {"action": "rounds-exhausted", **head, "rounds": state["rounds"], **rounds,
                    "after_last_round": entry["after_last_round"], **tail}
        if stage["stage"] == "build" and (check := checking()) is not None:
            return check
        members = stage.get("text_only", stage["roles"]) if state["text_only"] else stage["roles"]
        dispatch = config_get("dispatch") or {}
        count = planners(entry, state) if stage["stage"] == "plan" else 0

        def row(rid):
            names = needs_from_var(data, base, rid)
            if count > 1:
                names = [key for key in names if key not in PLAN_INPUTS]
            return {**role_row(data, rid, dispatch, class_of(data, level), chosen[stage["stage"]]), "vars": names}

        if count > 1:
            rows, extra = competition_step(folder, state, stage, count, row)
        else:
            rows = [row(rid) for rid in members]
            reviewed = reviewed_stage(stage["stage"])
            extra = {"sent_back": state["sent_back"].get(reviewed, 0)} if reviewed is not None else {}
        if hold is not None and hold["stage"] == stage["stage"]:
            extra["wait_until"] = hold["until"]
        return {"action": "run", **head, "text_only": state["text_only"], "stage": stage["stage"], "roles": rows,
                "panel": stage.get("panel", False), "n": state["seq"] + 1,
                "round": state["rounds"] + 1 if stage["stage"] in ("build", "review") else 1, **rounds, **extra,
                **tail}
    if waiting:
        return gate(waiting[0])
    return {"action": "finished", **head, **tail}


def expected(step: dict) -> str:
    """What next asks for, in words, for a refusal."""
    if step["action"] == "run":
        return f"next for {step['item']} is to run stage {step['stage']}"
    if step["action"] == "gate":
        return f"next for {step['item']} is the gate after {step['after']}, passed by {step['who']}"
    if step["action"] == "confidence":
        return f"next for {step['item']} is the confidence check: roles.py confidence {step['item']} --repo <repo>"
    if step["action"] == "stopped":
        return (f"{step['item']} is stopped on stage {step['stage']} (class {step['class']}); resume {step['item']} "
                f"clears it")
    if step["action"] == "rounds-exhausted":
        return (f"{step['item']} is past its last review round ({step['rounds']} failed, review_rounds "
                f"{step['review_rounds']}, extra_rounds {step['extra_rounds']}); relevel --more-rounds gives more")
    if step["action"] == "dropped":
        return f"{step['item']} was dropped at {step['at']}: {step['note']}"
    return f"{step['item']} is finished"


def no_pipeline(item: str) -> Refused:
    return Refused(f"roles: {item} has no pipeline; run start first")


def item_profile(args, raw: dict, profiles: dict, state: dict, base: Path,
                 switching: bool = False) -> tuple[dict, dict]:
    """The map with the profile the item's state records, as the settings hold it at this call, and that profile.
    A --profile that is not the state's is refused, but when switching (relevel), where it is the one to use."""
    if switching and args.profile is not None:
        return use_profile(raw, profiles, args.profile, base)
    name = state["profile"]
    if args.profile is not None and profile_name(args.profile) != name:
        raise Refused(f"roles: {args.item} runs with profile {name or DEFAULT}, not {args.profile}; relevel "
                      f"--profile changes it")
    if name is not None and name not in profiles:
        raise Refused(f"roles: {args.item} runs with profile {name}, which the settings no longer have; the "
                      f"profiles: {', '.join([DEFAULT, *sorted(profiles)])}; relevel --profile picks another")
    return use_profile(raw, profiles, name, base)


def stale_alignment(data: dict, raw: dict, state: dict, profile: dict) -> str | None:
    """Why the recorded alignment page no longer holds, or None: the profile's content is not the one the page was
    given at, or the item's level (with the profile applied: data) has no alignment gate that still waits or was
    passed after the page was written."""
    page = state["alignment"]
    if page is None:
        return None
    if page.get("profile_hash") != profile_hash(state["profile"], profile):
        return "the profile changed"
    entry = data["levels"][str(state["level"])]
    gate = alignment_gate(entry)
    if gate is None or page.get("level", state["level"]) != state["level"]:
        return "the gate is gone"
    passed = passed_gates(state, stage_names(entry), full_names(raw, state["level"]))
    return "the gate is gone" if gate in passed and passed[gate] < page["at"] else None


def forget_stale_alignment(data: dict, raw: dict, state: dict, profile: dict) -> bool:
    """Forget a page stale_alignment finds no longer holding, and log why; whether it did."""
    reason = stale_alignment(data, raw, state, profile)
    if reason is not None:
        state["alignment"] = None
        log(state, f"alignment page forgotten: {reason}")
    return reason is not None


@contextlib.contextmanager
def changing(args, switching: bool = False):
    """The map with the item's profile applied, the map without it, its folder, the item's folder, its state, and
    the profile, held under the lock while a command changes it. An item with no pipeline is refused before
    anything is made, the lock file included. A stale alignment page is forgotten, and the state written, first.
    switching: relevel, where --profile is the profile to change to, and which forgets a stale page itself."""
    raw, path, profiles = read_map(args.map)
    folder = item_folder(args.item, args.dir, create=False)
    if not (folder / STATE_FILE).is_file():
        if (folder / STATE_FILE).exists():
            raise Refused(f"roles: {folder / STATE_FILE}: not a regular file; the file is left as it is")
        raise no_pipeline(args.item)
    with state_lock(folder):
        state = read_state(folder, args.item)
        if state is None:
            raise no_pipeline(args.item)
        if state["dropped"] is not None:
            raise Refused(f"roles: {args.item} was dropped at {state['dropped']['at']} ({state['dropped']['note']}); "
                          f"a dropped item stays closed: take it up again as a new item")
        data, profile = item_profile(args, raw, profiles, state, path.parent, switching)
        if not switching and refresh_state(data, raw, state, profile, folder):
            write_state(folder, state)
        yield data, raw, path.parent, folder, state, profile


def reading(args, raw: dict, path: Path, profiles: dict, folder: Path, state: dict) -> tuple[dict, dict, dict]:
    """For a command that only reads the state (next, status): the profiled map, the profile, and the state, after
    a stale alignment page was forgotten and the state written under the lock; no lock when nothing is stale."""
    data, profile = item_profile(args, raw, profiles, state, path.parent)
    if (not stale_plan(data, state, folder) and not contest_scope_moved(data, state, folder)
            and stale_alignment(data, raw, state, profile) is None):
        return data, profile, state
    with state_lock(folder):
        state = read_state(folder, args.item)
        if state is None:
            raise no_pipeline(args.item)
        data, profile = item_profile(args, raw, profiles, state, path.parent)
        if refresh_state(data, raw, state, profile, folder):
            write_state(folder, state)
    return data, profile, state


def drop_stale_alignment(data: dict, raw: dict, state: dict) -> None:
    """Forget the page once its gate is no longer passed: a yes given later was not given to that page."""
    entry = data["levels"][str(state["level"])]
    gate = alignment_gate(entry)
    passed = passed_gates(state, stage_names(entry), full_names(raw, state["level"]))
    if state["alignment"] is not None and (gate is None or gate not in passed):
        state["alignment"] = None


def reopen_from(state: dict, full: list[str], stage: str, raw: dict) -> None:
    """Take out of done the stage and every stage after it in the level's order as the map has it (full: stages a
    profile drops included), and every stage the level lacks that some level of the map (raw) has after it (one done
    at another level, as refine before a relevel), and the gates passed after them. Their strikes, and a limit wait
    on one of them, go; a stop stays until resume."""
    dropped = set(full[full.index(stage):])
    for entry in raw["levels"].values():
        names = stage_names(entry)
        if stage in names:
            dropped |= {name for name in names[names.index(stage):] if name not in full}
    state["done"] = [entry for entry in state["done"] if entry["stage"] not in dropped]
    state["gates"] = [entry for entry in state["gates"] if entry["after"] not in dropped]
    forget_holds(state, dropped)
    if "plan" in dropped and ("competition" in state or planners(raw["levels"][str(state["level"])], state) > 1):
        new_generation(state, f"back to {stage}")


def forget_holds(state: dict, stages: set[str]) -> None:
    """Delete the strikes of these stages, and a limit wait (a hold with until) on one of them."""
    state["strikes"] = {key: count for key, count in state["strikes"].items() if strike_stage(key) not in stages}
    hold = state["hold"]
    if hold is not None and "until" in hold and hold["stage"] in stages:
        state["hold"] = None


def clear_stage(state: dict, stage: str) -> None:
    """A stage that ran: its strikes go, and any hold on it."""
    forget_holds(state, {stage})
    if state["hold"] is not None and state["hold"]["stage"] == stage:
        state["hold"] = None


def log(state: dict, what: str, note: str | None = None) -> None:
    state["log"].append({"at": now(), "what": what + (f": {note}" if note else "")})


def command_start(args) -> dict:
    level_arg(args.level)
    raw, path, profiles = read_map(args.map)
    data, profile = use_profile(raw, profiles, args.profile, path.parent)
    if args.candidates is not None:
        if not valid_count(args.candidates):
            raise Refused("roles: --candidates must be 2 or 3")
        plan = plan_stage(data["levels"][str(args.level)])
        if not plan:
            raise Refused(f"roles: --candidates: level {args.level} has no plan stage")
        if "judge" not in plan:
            raise Refused("roles: --candidates needs a plan stage with a judge")
    folder = item_folder(args.item, args.dir, create=True)
    with state_lock(folder):
        if read_state(folder, args.item) is not None:
            raise Refused(f"roles: {args.item} already has a pipeline in {folder / STATE_FILE}; use next, or "
                          f"relevel to change its level")
        state = {"version": 1, "item": args.item, "level": args.level, "text_only": args.text_only, "rounds": 0,
                 "extra_rounds": 0, "seq": 0, "done": [], "gates": [], "log": [], "sent_back": {}, "alignment": None,
                 "profile": profile_name(args.profile), "confidence": None, "cleared": [], "hold": None,
                 "strikes": {}, "dropped": None, "replies": []}
        if args.candidates is not None:
            state["competition"] = {"candidates": args.candidates, "gen": 1, "competed": None}
        log(state, f"started at level {args.level}" + (", text-only" if args.text_only else "")
            + (f", profile {state['profile']}" if state["profile"] else ""))
        write_state(folder, state)
    return next_step(data, raw, path.parent, state, folder, profile)


def item_next(args, raw: dict, path: Path, profiles: dict) -> dict:
    """What next prints for args.item (with its --dir and --profile), from the map read once by the caller."""
    folder = item_folder(args.item, args.dir, create=False)
    state = read_state(folder, args.item)
    if state is None:
        raise no_pipeline(args.item)
    if state["dropped"] is not None:
        return dropped_step(state, folder)
    data, profile, state = reading(args, raw, path, profiles, folder, state)
    return next_step(data, raw, path.parent, state, folder, profile)


def command_next(args) -> dict:
    if (step := dropped_read(args)) is not None:
        return step["next"]
    raw, path, profiles = read_map(args.map)
    return item_next(args, raw, path, profiles)


def dropped_read(args) -> dict | None:
    """What status prints for a dropped item, read before the map, which a dropped item never needs; else None."""
    folder = item_folder(args.item, args.dir, create=False)
    state = read_state(folder, args.item) if (folder / STATE_FILE).is_file() else None
    if state is None or state["dropped"] is None:
        return None
    return {**state, "started": True, "file": str(folder / STATE_FILE), "next": dropped_step(state, folder)}


def command_status(args) -> dict:
    if (found := dropped_read(args)) is not None:
        return found
    raw, path, profiles = read_map(args.map)
    folder = item_folder(args.item, args.dir, create=False)
    state = read_state(folder, args.item)
    if state is None:
        return {"item": args.item, "started": False, "file": str(folder / STATE_FILE)}
    if state["dropped"] is not None:
        return {**state, "started": True, "file": str(folder / STATE_FILE), "next": dropped_step(state, folder)}
    if args.read_only:
        data, profile = item_profile(args, raw, profiles, state, path.parent)
        state = copy.deepcopy(state)
        refresh_state(data, raw, state, profile, folder)
    else:
        data, profile, state = reading(args, raw, path, profiles, folder, state)
    return {**state, "started": True, "file": str(folder / STATE_FILE),
            "next": next_step(data, raw, path.parent, state, folder, profile)}


def one_line(note: str | None) -> str | None:
    if note is not None and (not note.strip() or len(note.splitlines()) != 1 or len(note) > NOTE_MAX):
        raise Refused(f"roles: --note must be one non-blank line of at most {NOTE_MAX} characters")
    return note


def kind_args(args) -> None:
    """Refuse a --kind, --role, or --wait that does not fit, before anything is read or written."""
    if args.candidate is not None and (args.kind != "schema" or args.role != "plan"):
        raise Refused("roles: --candidate needs --kind schema --role plan")
    if args.gen is not None and args.kind != "schema":
        raise Refused("roles: --gen on done needs --kind schema")
    if args.kind is not None and args.kind not in KINDS:
        raise Refused(f"roles: --kind must be one of {', '.join(KINDS)}")
    if args.kind is not None and not args.fail:
        raise Refused("roles: --kind needs --fail")
    if args.role is not None and args.kind != "schema":
        raise Refused("roles: --role is only for --kind schema")
    if args.kind == "schema" and args.role is None:
        raise Refused("roles: --kind schema needs --role, the role whose reply failed")
    if args.wait is not None and args.kind != "limit":
        raise Refused("roles: --wait is only for --kind limit")
    if args.wait is not None and not 1 <= args.wait <= WAIT_MAX:
        raise Refused(f"roles: --wait must be from 1 to {WAIT_MAX} seconds")


def plan_target(data: dict, state: dict) -> str:
    """Where base-moved goes back to: plan, or build where the level (with the profile applied) has no plan."""
    return "plan" if "plan" in stage_names(data["levels"][str(state["level"])]) else "build"


def failed_for(args, data: dict, raw: dict, state: dict, step: dict, note: str | None) -> None:
    """Record a --fail --kind failure: no review round, no stage sent back, seq as it is."""
    stage = args.stage
    if args.kind == "schema":
        running = [row["role"] for row in step["roles"]]
        if args.role not in running:
            raise Refused(f"roles: stage {stage} of {args.item} does not run {args.role}; it runs: "
                          f"{', '.join(running)}")
        key = f"schema:{stage}:{args.role}"
        if "phase" in step and args.gen != step["gen"]:
            raise Refused(f"roles: expected --gen {step['gen']}, got {args.gen}: the competition moved on; run next")
        if "phase" not in step and args.gen is not None:
            raise Refused("roles: --gen is only for a competing plan")
        if step.get("phase") == "plan":
            if args.candidate not in [row["candidate"] for row in step["roles"]]:
                raise Refused("roles: --candidate must name a pending planner")
            key += f"@c{args.candidate}g{step['gen']}"
        elif args.candidate is not None:
            raise Refused("roles: --candidate is only for competing planners")
        elif "phase" in step:
            key += f"@g{step['gen']}"
        strike = state["strikes"][key] = state["strikes"].get(key, 0) + 1
        if strike >= 2:
            state["hold"] = {"stage": stage, "class": "schema", "role": args.role, "at": now()}
            if args.candidate is not None:
                state["hold"]["candidate"] = args.candidate
        log(state, f"{stage} {'stopped' if strike >= 2 else 'failed'} (class schema, role {args.role}, strike "
                   f"{strike})", note)
    elif args.kind == "limit":
        key = f"limit:{stage}"
        tries = state["strikes"][key] = state["strikes"].get(key, 0) + 1
        state["hold"] = {"stage": stage, "class": "limit", "at": now()}
        if tries >= LIMIT_TRIES:
            log(state, f"{stage} stopped (class limit, try {tries} of {LIMIT_TRIES})", note)
        else:
            until = moment(state["hold"]["at"]) + datetime.timedelta(seconds=args.wait or LIMIT_WAIT)
            state["hold"]["until"] = until.strftime(TIME)
            log(state, f"{stage} failed (class limit, try {tries} of {LIMIT_TRIES}, wait until "
                       f"{state['hold']['until']})", note)
    elif args.kind == "auth":
        state["hold"] = {"stage": stage, "class": "auth", "at": now()}
        log(state, f"{stage} paused (class auth)", note)
    else:
        target = plan_target(data, state)
        names = stage_names(data["levels"][str(state["level"])])
        if names.index(stage) < names.index(target):
            raise Refused(f"roles: --kind base-moved goes back to {target}, and {stage} comes before it; run "
                          f"{stage} again")
        if target == "build" and state.get("competition", {}).get("competed"):
            invalidate_plan(data, raw, state, "base moved")
        reopen_from(state, full_names(raw, state["level"]), target, raw)
        drop_stale_alignment(data, raw, state)
        log(state, f"{stage} failed (class base-moved), back to {target}", note)


def review_replies(data: dict, folder: Path, state: dict, step: dict, failed: bool) -> None:
    """Refuse done review unless every role the stage runs saved a reply at its n, and, without --fail, unless
    each of them whose returns hold verdict says pass."""
    roles = [row["role"] for row in step["roles"]]
    recorded = {entry["file"].casefold(): entry for entry in state["replies"]}
    saved = {}
    for role in roles:
        path = reply_file(folder, step["n"], "review", role)
        meta = recorded.get(path.name.casefold())
        if meta is not None and (meta["stage"], meta["role"]) != ("review", role):
            continue
        if path.is_file():
            saved[role] = read_reply(path)
    missing = [role for role in roles if role not in saved]
    if missing:
        raise Refused(f"roles: done review needs a saved reply from: {', '.join(missing)}; pipe each through reply "
                      f"first")
    wrong = [f"{role}: {shown(saved[role]['verdict']) if 'verdict' in saved[role] else 'no verdict'}"
             for role in roles if VERDICT in data["roles"][role]["returns"] and saved[role].get(VERDICT) != "pass"]
    if wrong and not failed:
        raise Refused(f"roles: done review without --fail needs verdict pass from every reviewer; {'; '.join(wrong)}")


def command_done(args) -> dict:
    note = one_line(args.note)
    kind_args(args)
    published = None
    with changing(args) as (data, raw, base, folder, state, profile):
        if args.n is not None and args.n != state["seq"] + 1:
            raise Refused(f"roles: --n {args.n} is not {state['seq'] + 1}: another session already recorded "
                          f"something for {args.item}; run next again")
        step = next_step(data, raw, base, state, folder, profile)
        if step["action"] != "run" or step["stage"] != args.stage:
            raise Refused(f"roles: {expected(step)}, not done {args.stage}")
        if args.kind is not None:
            failed_for(args, data, raw, state, step, note)
            write_state(folder, state)
            return next_step(data, raw, base, state, folder, profile)
        if args.stage == "review":
            review_replies(data, folder, state, step, args.fail)
        reviewed = reviewed_stage(args.stage)
        if args.fail and args.stage != "review" and reviewed is None:
            raise Refused(f"roles: --fail is only for the stage named review or a stage named <stage>-review, not "
                          f"{args.stage}")
        state["seq"] += 1
        full = full_names(raw, state["level"])
        if args.fail and reviewed is not None:
            reopen_from(state, full, reviewed, raw)
            drop_stale_alignment(data, raw, state)
            state["sent_back"][reviewed] = state["sent_back"].get(reviewed, 0) + 1
            log(state, f"{args.stage} failed", note)
        elif args.fail:
            state["rounds"] += 1
            reopen_from(state, full, "build", raw)
            log(state, f"review failed, round {state['rounds']}", note)
        else:
            clear_stage(state, args.stage)
            state["done"].append({"stage": args.stage, "at": now(), **({"note": note} if note else {})})
            published = publish_plan(folder, data["levels"][str(state["level"])], step, state) \
                if "phase" in step else None
            log(state, f"done {args.stage}{published[0] if published else ''}", note)
        try:
            write_state(folder, state)
        except BaseException:
            if published:  # the state still says plan is pending: take back the plan it would not record
                _, path, before = published
                if before is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(before)
            raise
    return next_step(data, raw, base, state, folder, profile)


def role_verdict(raw: dict, folder: Path, state: dict, step: dict) -> None:
    """Refuse the gate's role as the one who passes it unless the role's returns declare verdict and its last saved
    reply, recorded in save order under its role, still matches on disk and has verdict pass."""
    who = step["who"]
    if VERDICT not in raw["roles"][who]["returns"]:
        raise Refused(f"roles: {who} passes the gate after {step['after']} only with verdict pass, and {who} returns "
                      f"no verdict; ask the user, then gate {step['item']} {step['after']} --by user --who {who}")
    entries = [entry for entry in state["replies"] if entry["role"] == who]
    if entries:
        latest = max(entries, key=lambda entry: entry["order"])
        path = folder / "stages" / latest["file"]
        if not path.is_file():
            why = f"its last saved reply {path} is missing"
        else:
            try:
                raw_bytes = path.read_bytes()
            except OSError as error:
                raise Refused(f"roles: {path} is not one JSON object ({error})")
            if hashlib.sha256(raw_bytes).hexdigest() != latest["sha256"]:
                why = f"its last saved reply {path} changed since {who} saved it at stage {latest['stage']}"
            else:
                try:
                    reply = json.loads(raw_bytes.decode("utf-8"), object_pairs_hook=no_duplicates)
                except (UnicodeDecodeError, ValueError, RecursionError) as error:
                    raise Refused(f"roles: {path} is not one JSON object ({error})")
                if not isinstance(reply, dict):
                    raise Refused(f"roles: {path} is not one JSON object")
                if reply.get(VERDICT) == "pass":
                    return
                why = f"its last reply has {f'verdict {shown(reply[VERDICT])}' if VERDICT in reply else 'no verdict'}"
    else:
        stages = {stage["stage"] for level in raw["levels"].values() for stage in level["stages"]
                  if who in stage["roles"] or who in stage.get("text_only", [])}
        why = "it has no saved reply"
        if any(latest_reply(folder, stage, who) is not None for stage in stages):
            why = "its reply file was saved before replies were recorded, so reply must save it again"
    raise Refused(f"roles: {who} passes the gate after {step['after']} only with verdict pass, and {why}; ask the "
                  f"user, then gate {step['item']} {step['after']} --by user --who {who}")


def command_gate(args) -> dict:
    with changing(args) as (data, raw, base, folder, state, profile):
        step = next_step(data, raw, base, state, folder, profile)
        if (step["action"] != "gate" or step["after"] != args.after
                or (args.by != "user" and step["who"] != args.by)
                or (args.who is not None and step["who"] != args.who)):
            meant = f" (who {args.who})" if args.who is not None else ""
            raise Refused(f"roles: {expected(step)}, not the gate after {args.after}{meant} by {args.by}")
        whos = [gate["who"] for gate in data["levels"][str(state["level"])]["gates"] if gate["after"] == args.after]
        if args.by == "user" and args.who is None and len(whos) > 1:
            raise Refused(f"roles: {len(whos)} gates follow {args.after} at level {state['level']} "
                          f"({', '.join(whos)}): name the one meant with --who")
        if args.by != "user":
            role_verdict(raw, folder, state, step)
        passing = {"after": args.after, "by": step["who"], "at": now()}
        if args.by != step["who"]:
            passing["passed_by"] = args.by
        state["gates"].append(passing)
        log(state, f"gate after {args.after} passed by {args.by}")
        write_state(folder, state)
    return next_step(data, raw, base, state, folder, profile)


def command_reopen(args) -> dict:
    note = one_line(args.note)
    with changing(args) as (data, raw, base, folder, state, profile):
        names = stage_names(data["levels"][str(state["level"])])
        done = [entry["stage"] for entry in state["done"]]
        if args.stage not in names or args.stage not in done:
            raise Refused(f"roles: {args.stage} is not a done stage of level {state['level']}; done there: "
                          f"{', '.join(name for name in names if name in done) or 'none'}")
        reopen_from(state, full_names(raw, state["level"]), args.stage, raw)
        drop_stale_alignment(data, raw, state)
        log(state, f"reopened {args.stage}", note)
        write_state(folder, state)
    return next_step(data, raw, base, state, folder, profile)


def command_resume(args) -> dict:
    note = one_line(args.note)
    with changing(args) as (data, raw, base, folder, state, profile):
        hold = state["hold"]
        if hold is None:
            raise Refused(f"roles: {args.item} is not stopped")
        if "until" in hold:
            raise Refused(f"roles: a limit wait ends at {hold['until']}; run the stage then")
        state["hold"] = None
        forget_holds(state, {hold["stage"]})
        log(state, f"resumed {hold['stage']} (class {hold['class']})", note)
        write_state(folder, state)
    return next_step(data, raw, base, state, folder, profile)


def command_drop(args) -> dict:
    if problem := text_problem(args.note, NOTE_MAX):
        raise Refused(f"roles: --note {problem}")
    note = args.note
    with changing(args) as (data, raw, base, folder, state, profile):
        if next_step(data, raw, base, state, folder, profile)["action"] == "finished":
            raise Refused(f"roles: {args.item} is finished; there is nothing left to drop")
        state["dropped"] = {"at": now(), "note": note}
        log(state, "dropped", note)
        write_state(folder, state)
    return next_step(data, raw, base, state, folder, profile)


def command_relevel(args) -> dict:
    if args.level is None and args.kind is None and args.more_rounds is None and args.profile is None:
        raise Refused("roles: relevel needs --level, --text-only or --code, or --more-rounds (or --profile, to "
                      "change the item's profile)")
    level_arg(args.level)
    if args.more_rounds is not None and not 1 <= args.more_rounds <= MAX_ROUNDS:
        raise Refused(f"roles: --more-rounds must be from 1 to {MAX_ROUNDS}")
    with changing(args, switching=True) as (data, raw, base, folder, state, profile):
        if args.more_rounds is not None and state["extra_rounds"] + args.more_rounds > MAX_EXTRA_ROUNDS:
            raise Refused(f"roles: {args.item} already has {state['extra_rounds']} extra review rounds; at most "
                          f"{MAX_EXTRA_ROUNDS} in all")
        before = {"level": state["level"], "profile": state["profile"]}
        if args.level is not None and args.level != state["level"]:
            log(state, f"level {state['level']} to {args.level}")
            state["level"] = args.level
        if args.kind is not None and (args.kind == "text") != state["text_only"]:
            state["text_only"] = args.kind == "text"
            log(state, "now text-only" if state["text_only"] else "now changes code")
        if args.profile is not None and profile_name(args.profile) != state["profile"]:
            log(state, f"profile {state['profile'] or DEFAULT} to {profile_name(args.profile) or DEFAULT}")
            state["profile"] = profile_name(args.profile)
        if state["alignment"] is not None and (
                (args.level is not None and args.level != before["level"])
                or (args.profile is not None and profile_name(args.profile) != before["profile"])):
            state["alignment"] = None  # the page was approved for another level or profile
            log(state, "alignment page forgotten: the level or the profile changed")
        old = planners(raw["levels"][str(before["level"])], state)
        new = planners(data["levels"][str(state["level"])], state)
        if any(d["stage"] == "plan" for d in state["done"]):
            if new > 1 and not state.get("competition", {}).get("competed"):
                invalidate_plan(data, raw, state, f"level {state['level']} runs competing plans and the plan "
                                "was made by one planner")
        elif old != new and max(old, new) > 1:
            new_generation(state, "planner count changed")
        count = state.get("competition", {}).get("candidates")
        if count and old and not new:
            log(state, f"candidates {count} inactive: level {state['level']} has no plan stage")
        refresh_state(data, raw, state, profile, folder)
        names = set(stage_names(data["levels"][str(state["level"])]))
        gone = {strike_stage(key) for key in state["strikes"]} - names
        if state["hold"] is not None and "until" in state["hold"] and state["hold"]["stage"] not in names:
            log(state, f"limit wait on {state['hold']['stage']} dropped: level {state['level']}, with the item's "
                       f"profile, does not run {state['hold']['stage']}")
            gone.add(state["hold"]["stage"])
        forget_holds(state, gone)
        if args.more_rounds is not None:
            # N rounds past where the item stands: a level lowered after failed rounds may sit far past its limit
            limit = data["levels"][str(state["level"])]["review_rounds"]
            extra = max(state["extra_rounds"] + args.more_rounds, state["rounds"] - limit + args.more_rounds - 1)
            if extra > MAX_EXTRA_ROUNDS:
                raise Refused(f"roles: {args.item} would have {extra} extra review rounds; at most "
                              f"{MAX_EXTRA_ROUNDS} in all")
            log(state, f"{args.more_rounds} more review rounds: extra_rounds {state['extra_rounds']} to {extra}")
            state["extra_rounds"] = extra
        write_state(folder, state)
    return next_step(data, raw, base, state, folder, profile)


# The alignment page: what the user reads before saying yes, written beside the item's pipeline.json.

TEMPLATE = MOD_DIR / "templates" / "alignment.html"
STDIN_MAX = 1 << 20  # bytes
ENTRY_MAX = 400
NAME_MAX = 200
REVIEWERS_MAX = 10
LINE_BREAKS = set("\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")  # every break str.splitlines() knows, as threads.py
ALIGN_LISTS = {"summary": (1, 5), "decisions": (0, 30), "risks": (0, 30), "out": (0, 30), "validation": (0, 30)}
COVERS = {"push": ("branch", "remote"), "pr": ("base",), "review": ("reviewers",)}  # in the order they happen
SECTIONS = (("decisions", "Decisions"), ("risks", "Risks"), ("out", "What stays out"),
            ("validation", "How it will be validated"), ("covers", "What your yes covers"))
NO_COVER = "A yes covers nothing beyond going on."
SLOT = re.compile(r"\{\{([a-z_]+)\}\}")


def stdin_object(raw: bytes, verb: str) -> dict:
    """The one JSON object the bytes on stdin hold, at most STDIN_MAX of them, no key twice; else refused."""
    if len(raw) > STDIN_MAX:
        raise Refused(f"roles: stdin holds more than {STDIN_MAX} bytes")
    if not raw.strip():
        raise Refused(f"roles: {verb} reads one JSON object on stdin, and stdin is empty")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates)
    except RecursionError:
        raise Refused("roles: stdin is nested too deep")
    except UnicodeDecodeError as error:
        raise Refused(f"roles: stdin is not UTF-8 ({error.reason})")
    except ValueError as error:
        raise Refused(f"roles: stdin is not JSON ({error})")
    if not isinstance(data, dict):
        raise Refused("roles: stdin must be one JSON object")
    return data


def read_alignment(raw: bytes) -> dict:
    """The checked content of the page from the bytes on stdin; anything off is refused, never trimmed."""
    data = stdin_object(raw, "align")
    errors = [f"unknown key {key}" for key in sorted(set(data) - set(ALIGN_LISTS) - {"covers"})]
    errors += [f"{key} is missing" for key in ALIGN_LISTS if key not in data]
    for key, (fewest, most) in ALIGN_LISTS.items():
        value = data.get(key, [])
        if not isinstance(value, list):
            errors.append(f"{key} must be a list")
        elif not fewest <= len(value) <= most:
            errors.append(f"{key} holds {len(value)} entries; it takes {fewest} to {most}")
        else:
            errors += [f"{key}.{index}: {problem}" for index, entry in enumerate(value)
                       for problem in [text_problem(entry, ENTRY_MAX)] if problem]
    covers = data.get("covers", {})
    errors += covers_problems(covers)
    if errors:
        raise Refused("\n".join(f"roles: stdin: {error}; nothing was written" for error in errors))
    return {**{key: data[key] for key in ALIGN_LISTS}, "covers": covers}


def text_problem(entry, most: int) -> str | None:
    """Why a text is not one non-blank line of at most `most` characters of valid Unicode, or None."""
    if not isinstance(entry, str):
        return f"must be a string, not {shown(entry)}"
    try:
        entry.encode("utf-8")
    except UnicodeEncodeError:
        return "holds a lone surrogate, which is not valid Unicode"
    if not entry.strip():
        return "is blank"
    if LINE_BREAKS.intersection(entry):
        return "must be one line, with no line break"
    if len(entry) > most:
        return f"has {len(entry)} characters; at most {most}"
    return None


def covers_problems(covers) -> list[str]:
    """What is wrong with a covers object: {"push": {branch, remote}, "pr": {base}, "review": {reviewers}}."""
    if not isinstance(covers, dict):
        return ["covers must be an object with push, pr, and review, each optional"]
    errors = [f"covers: unknown key {key}" for key in sorted(set(covers) - set(COVERS))]
    if "pr" in covers and "push" not in covers:
        errors.append("covers: pr needs push: a pull request is opened from the pushed branch")
    if "review" in covers and "pr" not in covers:
        errors.append("covers: review needs pr: review is requested on the pull request")
    for key, names in COVERS.items():
        if key not in covers:
            continue
        value = covers[key]
        if not isinstance(value, dict):
            errors.append(f"covers.{key} must be an object with {', '.join(names)}")
            continue
        errors += [f"covers.{key}: unknown key {name}" for name in sorted(set(value) - set(names))]
        errors += [f"covers.{key}.{name} is missing" for name in names if name not in value]
        for name in (name for name in names if name in value):
            if name != "reviewers":
                problem = text_problem(value[name], NAME_MAX)
                errors += [f"covers.{key}.{name}: {problem}"] if problem else []
            elif not isinstance(value[name], list) or not 1 <= len(value[name]) <= REVIEWERS_MAX:
                errors.append(f"covers.review.reviewers must name 1 to {REVIEWERS_MAX} reviewers")
            else:
                errors += [f"covers.review.reviewers.{index}: {problem}" for index, entry in enumerate(value[name])
                           for problem in [text_problem(entry, NAME_MAX)] if problem]
    return errors


def covers_lines(covers: dict) -> list[str]:
    """What the yes allows, one line per key given, in the order the steps happen; the one line when none."""
    lines = []
    if "push" in covers:
        lines.append(f"push the branch {covers['push']['branch']} to {covers['push']['remote']}, once the "
                     f"repository's tests pass on it")
    if "pr" in covers:
        lines.append(f"open a pull request from it into {covers['pr']['base']}")
    if "review" in covers:
        lines.append(f"request review from {', '.join(covers['review']['reviewers'])}, once the checks on the "
                     f"pull request are green")
    return lines or [NO_COVER]


def fill_template(template: str, values: dict[str, str]) -> str:
    """Put each value in its {{slot}}. The template must hold every slot of values and no other: a slot missing
    or one left unfilled is refused. One pass, so a value holding {{x}} stays as it is."""
    found = set(SLOT.findall(template))
    if found != set(values):
        missing, unknown = sorted(set(values) - found), sorted(found - set(values))
        raise Refused(f"roles: {TEMPLATE.name}: " + "; ".join(
            part for part in (f"no slot for {', '.join(missing)}" if missing else "",
                              f"no value for {', '.join(unknown)}" if unknown else "") if part))
    return SLOT.sub(lambda match: values[match.group(1)], template)


def page_html(template: str, item: str, level: int, page: dict) -> str:
    def items(entries: list[str]) -> str:
        if not entries:
            return '<p class="none">none</p>'
        return "<ul>\n" + "\n".join(f"<li>{html.escape(entry)}</li>" for entry in entries) + "\n</ul>"
    values = {key: items(page[key]) for key, _ in SECTIONS if key != "covers"}
    lines = covers_lines(page["covers"])
    values["covers"] = f"<p>{html.escape(NO_COVER)}</p>" if lines == [NO_COVER] else items(lines)
    values.update(item=html.escape(item), level=str(level),
                  summary="\n".join(f"<p>{html.escape(line)}</p>" for line in page["summary"]))
    return fill_template(template, values)


def page_markdown(item: str, level: int, page: dict) -> str:
    lines = [f"{item} · level {level}", "", "# Alignment", ""]
    lines += [part for line in page["summary"] for part in (f"> {line}", ">")][:-1]
    for key, title in SECTIONS:
        lines += ["", f"## {title}", ""]
        if key == "covers":
            built = covers_lines(page["covers"])
            lines += built if built == [NO_COVER] else [f"- {line}" for line in built]
        else:
            lines += [f"- {entry}" for entry in page[key]] or ["none"]
    return "\n".join(lines) + "\n"


def temp_file(folder: Path, name: str, text: str) -> str:
    """A 0600 temp file beside folder/name holding text, written and synced; its path."""
    handle, temp = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, 0o600)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise
    return temp


def write_pair(folder: Path, texts: dict[str, str]) -> None:
    """Write both files or neither: both temp files first, then the renames. When the second rename fails, the
    first file is put back as it was, or removed when there was none, and the error goes on."""
    for name in texts:
        if (folder / name).is_dir():
            raise Refused(f"roles: {folder / name} is a folder; nothing was written")
    temps = {}
    try:
        for name, text in texts.items():
            temps[name] = temp_file(folder, name, text)
        renamed = []
        for name, temp in temps.items():
            target = folder / name
            old = target.read_bytes() if target.is_file() else None
            try:
                os.replace(temp, target)
            except BaseException:
                for done_name, done_old in renamed:
                    if done_old is None:
                        with contextlib.suppress(OSError):
                            os.unlink(folder / done_name)
                    else:
                        os.replace(temp_bytes(folder, done_name, done_old), folder / done_name)
                raise
            renamed.append((name, old))
    finally:
        for temp in temps.values():
            with contextlib.suppress(OSError):
                os.unlink(temp)


def temp_bytes(folder: Path, name: str, data: bytes) -> str:
    handle, temp = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=folder)
    with os.fdopen(handle, "wb") as stream:
        stream.write(data)
    return temp


def command_align(args) -> dict:
    page = read_alignment(sys.stdin.buffer.read(STDIN_MAX + 1))
    try:
        template = TEMPLATE.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"roles: {TEMPLATE} cannot be read ({error})")
    with changing(args) as (data, raw, base, folder, state, profile):
        step = next_step(data, raw, base, state, folder, profile)
        if step["action"] != "gate" or not step["alignment"]:
            raise Refused(f"roles: align writes the page only while the alignment gate waits; {expected(step)}; "
                          f"nothing was written")
        if page["covers"] and not options_of(data)["alignment_covers_pr"]:
            raise Refused("roles: stdin: covers must be empty: the map's alignment_covers_pr is off, so the yes "
                          "covers nothing; nothing was written")
        if state["confidence"] is not None:
            page = {**page, "risks": page["risks"] + [f"Inferred, not verified: {line}"
                                                       for line in state["confidence"]["inferred"]]}
        texts = {"alignment.md": page_markdown(args.item, state["level"], page),
                 "alignment.html": page_html(template, args.item, state["level"], page)}
        write_pair(folder, texts)
        state["alignment"] = {"at": now(), "covers": page["covers"], "level": state["level"],
                              "profile_hash": profile_hash(state["profile"], profile)}
        log(state, "alignment page written")
        write_state(folder, state)
    return {"md": str(folder / "alignment.md"), "html": str(folder / "alignment.html"),
            "covers": covers_lines(page["covers"])}


# A role's reply: checked for scope_check, and for any rule REPLY_RULES holds for its role, then saved.

VERDICT = "verdict"
VERDICTS = ("pass", "fail")
REPLY_RULES: dict = {}  # role id -> a function from the parsed reply to the list of what is wrong with it
FINDING_KEYS = ("what", "class", "where")


def scope_check_problems(value) -> list[str]:
    """What is wrong with a reply's scope_check: an object of exactly in_scope (true or false) and findings, a list
    of objects of exactly what and where (one non-blank line each) and class (one of FINDING_CLASSES); in_scope is
    false exactly when a finding is blocking."""
    if not isinstance(value, dict):
        return ["scope_check must be an object"]
    errors = [f"scope_check: unknown key {key}" for key in sorted(set(value) - {"in_scope", "findings"})]
    in_scope, findings = value.get("in_scope"), value.get("findings")
    if "in_scope" not in value:
        errors.append("scope_check.in_scope is missing")
    elif not isinstance(in_scope, bool):
        errors.append("scope_check.in_scope must be true or false")
    if "findings" not in value:
        return errors + ["scope_check.findings is missing"]
    if not isinstance(findings, list):
        return errors + ["scope_check.findings must be a list"]
    for index, finding in enumerate(findings):
        at = f"scope_check.findings.{index}"
        if not isinstance(finding, dict):
            errors.append(f"{at} must be an object")
            continue
        errors += [f"{at}: unknown key {key}" for key in sorted(set(finding) - set(FINDING_KEYS))]
        for key in FINDING_KEYS:
            if key not in finding:
                errors.append(f"{at}.{key} is missing")
            elif key == "class":
                if finding[key] not in FINDING_CLASSES:
                    errors.append(f"{at}.class must be one of {', '.join(FINDING_CLASSES)}")
            elif problem := text_problem(finding[key], ENTRY_MAX):
                errors.append(f"{at}.{key} {problem}")
    if not errors:
        blocking = any(finding["class"] == "blocking" for finding in findings)
        if in_scope and blocking:
            errors.append("scope_check.in_scope is true, but a finding is blocking")
        elif not in_scope and not blocking:
            errors.append("scope_check.in_scope is false, but no finding is blocking")
    return errors


def reply_problems(role: str, returns: list[str], reply: dict) -> list[str]:
    """What keeps the reply from being saved: its scope_check, then, when the role's returns hold verdict, a verdict
    that is not pass or fail, then the rule REPLY_RULES holds for the role."""
    errors = ["scope_check is missing"] if SCOPE_CHECK not in reply else scope_check_problems(reply[SCOPE_CHECK])
    if VERDICT in returns and VERDICT not in reply:
        errors.append("verdict is missing")
    elif VERDICT in returns and reply[VERDICT] not in VERDICTS:
        errors.append(f"verdict must be pass or fail, not {shown(reply[VERDICT])}")
    errors += REPLY_RULES.get(role, lambda _: [])(reply)
    return list(dict.fromkeys(errors))  # a rule may name what the generic check named


def reply_file(folder: Path, n: int, stage: str, role: str) -> Path:
    return folder / "stages" / f"{n}-{stage}-{role}.json"


def latest_reply(folder: Path, stage: str, role: str) -> tuple[int, dict] | None:
    """The saved reply of the role at the stage with the highest n, and that n; None when there is none. One that
    is not one JSON object is refused, naming the file."""
    shape = re.compile(rf"([0-9]+)-{re.escape(stage)}-{re.escape(role)}\.json")
    found = [(int(match.group(1)), path) for path in (folder / "stages").glob("*.json")
             if (match := shape.fullmatch(path.name))] if (folder / "stages").is_dir() else []
    if not found:
        return None
    n, path = max(found)
    return n, read_reply(path)


def read_reply(path: Path) -> dict:
    """A saved reply; one that is not one JSON object is refused, naming the file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as error:
        raise Refused(f"roles: {path} is not one JSON object ({error})")
    if not isinstance(data, dict):
        raise Refused(f"roles: {path} is not one JSON object")
    return data


def checked_reply(raw: bytes, role: str, returns: list[str]) -> tuple[dict, str]:
    """The parsed reply and its text, once every rule passes; else each problem on its own line, as refused."""
    try:
        data = stdin_object(raw, "reply")
    except Refused as refusal:
        raise Refused(f"roles: {role}: {str(refusal).removeprefix('roles: ')}; nothing was saved")
    errors = reply_problems(role, returns, data)
    if errors:
        raise Refused("\n".join(f"roles: {role}: {error}; nothing was saved" for error in errors))
    return data, raw.decode("utf-8")


def reply_summary(path: Path | None, reply: dict) -> dict:
    scope = reply[SCOPE_CHECK]
    return {"file": None if path is None else str(path), "in_scope": scope["in_scope"],
            **{name: [{"what": f["what"], "where": f["where"]} for f in scope["findings"] if f["class"] == name]
               for name in FINDING_CLASSES}}


def save_competition_reply(args, step, folder, data, raw):
    stage = plan_stage(data["levels"][str(step["level"])])
    name, row = pending_role(args, step, stage)
    root = contest_folder(folder, step)
    target = root / f"{name}.json"
    reply, text = checked_reply(raw, args.role, data["roles"][args.role]["returns"])
    rule = {"rubric": rubric_problems, "judge": judge_shape}.get(name, candidate_problems)
    if rule != REPLY_RULES.get(args.role) and (errors := rule(reply)):
        reject_plan(errors[0])
    summary = reply_summary(target, reply)
    texts = {}
    if not (root / "scope.json").is_file():
        texts["scope.json"] = json.dumps(scope_print(folder, data["levels"][str(step["level"])])) + "\n"
    if args.candidate:
        path = root / "models.json"
        if path.exists():
            models = read_reply(path)
            if name not in models or models[name] != row["model"]:
                reject_plan("map or profile changed mid-generation, reopen scope to restart")
        else:
            models = {f"c{r['candidate']}": r["model"] for r in step["roles"]}
            texts[path.name] = json.dumps(models, indent=2) + "\n"
    elif name == "judge":
        merged = merge_plans(root, step["candidates"], reply)
        if merged is None:
            summary["diverged"] = reply["divergence"]
        else:
            texts["merged.json"] = json.dumps(merged, indent=2) + "\n"
            summary["merged"] = str(root / "merged.json")
    make_folder(root, "the competition folder")
    write_pair(root, {**texts, target.name: text})
    return summary


def record_reply(state: dict, n: int, stage: str, role: str, name: str, raw: bytes) -> None:
    """Record a reply saved under stages/ in save order, replacing any earlier record for that file."""
    replies = state["replies"]
    order = max((entry["order"] for entry in replies), default=0) + 1
    digest = hashlib.sha256(raw).hexdigest()
    state["replies"] = [entry for entry in replies if entry["file"].casefold() != name.casefold()]
    state["replies"].append({"order": order, "n": n, "stage": stage, "role": role, "file": name, "sha256": digest})


def publish_plan(folder, entry, step, state):
    if step["phase"] == "diverged":
        raise Refused(f"roles: plans diverged; run roles.py reopen {state['item']} scope --note REASON")
    if step["phase"] != "merged":
        raise Refused(f"roles: done plan needs a merged plan, still in phase {step['phase']}")
    root = contest_folder(folder, step)
    verdict = read_reply(root / "judge.json")
    models = read_reply(root / "models.json")
    picks = ", ".join(c + " " + (m or "conductor's pick") for c, m in models.items())
    gen = step["gen"]
    competition = state.setdefault("competition", {"gen": gen, "candidates": None})
    competition["competed"] = {"gen": gen, **scope_print(folder, entry)}
    path = reply_file(folder, step["n"], "plan", "plan")
    before = path.read_bytes() if path.is_file() else None
    make_folder(path.parent, "the item's stages folder")
    merged = merge_plans(root, step["candidates"], verdict)  # rebuilt and checked again, never read back
    text = json.dumps(merged, indent=2) + "\n"
    write_pair(path.parent, {path.name: text})
    record_reply(state, step["n"], "plan", "plan", path.name, path.read_bytes())
    return (f" (generation {gen}, base c{verdict['base']}, {len(verdict['grafts'])} grafts; models: {picks})",
            path, before)


def command_reply(args) -> dict:
    if args.check:
        no_competition_flags(args)
        if args.n is not None:
            raise Refused("roles: --n is not taken with --check, which saves nothing")
        if args.level is None:
            raise Refused("roles: reply --check needs --level")
    else:
        for flag, given in (("--level", args.level is not None), ("--text-only", args.text_only)):
            if given:
                raise Refused(f"roles: {flag} is only for --check; a pipeline's item has its own")
        if args.n is None:
            raise Refused("roles: reply needs --n, or --check")
    raw = sys.stdin.buffer.read(STDIN_MAX + 1)
    if args.check:
        level_arg(args.level)
        if not ITEM_ID.fullmatch(args.item):
            raise Refused(f"roles: {args.item!r} is not an item id")
        data, path, profiles = read_map(args.map)
        data, _ = use_profile(data, profiles, args.profile, path.parent)
        stage_of(data, args.level, args.role, args.stage, args.text_only)
        reply, _ = checked_reply(raw, args.role, data["roles"][args.role]["returns"])
        return reply_summary(None, reply)
    with changing(args) as (data, raw_map, base, folder, state, profile):
        if args.n != state["seq"] + 1:
            raise Refused(f"roles: --n {args.n} is not {state['seq'] + 1}: another session already recorded "
                          f"something for {args.item}; run next again")
        step = next_step(data, raw_map, base, state, folder, profile)
        if args.stage == "plan" and "phase" in step:
            return save_competition_reply(args, step, folder, data, raw)
        if step["action"] != "run" or step["stage"] != args.stage:
            raise Refused(f"roles: {expected(step)}, not reply {args.stage}")
        no_competition_flags(args)
        running = [row["role"] for row in step["roles"]]
        if args.role not in running:
            raise Refused(f"roles: stage {args.stage} of {args.item} does not run {args.role}; it runs: "
                          f"{', '.join(running)}")
        reply, text = checked_reply(raw, args.role, data["roles"][args.role]["returns"])
        target = reply_file(folder, args.n, args.stage, args.role)
        before = target.read_bytes() if target.is_file() else None
        make_folder(target.parent, "the item's stages folder")
        write_pair(target.parent, {target.name: text})
        record_reply(state, args.n, args.stage, args.role, target.name, target.read_bytes())
        try:
            write_state(folder, state)
        except BaseException:
            if before is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(before)
            raise
    return reply_summary(target, reply)


# Confidence: situate labels each answer, the plan says which answers each step rests on, and roles.py checks
# each quote with find_quote.py before the alignment gate or build.

FIND_QUOTE = MOD_DIR.parents[1] / "scripts" / "find_quote.py"
ANSWER_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,23}")
LABELS = ("verified", "inferred", "unknown")
SITUATE_FIELDS = ("ask", "state", "people", "unknown")
ANSWER_KEYS = ({"id", "text", "label"}, {"quote", "path", "link"})
FIND_QUOTE_EXITS = {2: "not found", 3: "ambiguous", 4: "too short", 5: "unreadable"}


def relative_path(value) -> bool:
    return is_text(value) and not Path(value).is_absolute() and not re.match(r"[A-Za-z]:|[\\/~]", value)


def situate_problems(reply: dict) -> list[str]:
    """What is wrong with a situate reply: ask, state, people, and unknown are lists of answers, each an object with
    id (ANSWER_ID, once across the four lists), text (one line), label (one of LABELS), and optionally quote, path,
    and link; a verified answer has a non-blank quote and a relative path; every answer in unknown is unknown."""
    errors, seen = [], []
    for field in SITUATE_FIELDS:
        if field not in reply:
            errors.append(f"{field} is missing")
            continue
        if not isinstance(reply[field], list):
            errors.append(f"{field} must be a list")
            continue
        required, optional = ANSWER_KEYS
        for index, answer in enumerate(reply[field]):
            at = f"{field}.{index}"
            if not isinstance(answer, dict) or not required <= set(answer):
                errors.append(f"{at} must be an object with id, text and label")
                continue
            errors += [f"{at}: unknown key {key}" for key in sorted(set(answer) - required - optional)]
            aid, label = answer["id"], answer["label"]
            if not (isinstance(aid, str) and ANSWER_ID.fullmatch(aid)):
                errors.append(f"{at}.id {shown(aid)} must be a letter then letters, digits, - or _")
            elif aid in seen:
                errors.append(f"id {aid} is used twice")
            else:
                seen.append(aid)
            if problem := text_problem(answer["text"], ENTRY_MAX):
                errors.append(f"{at}.text {problem}")
            if label not in LABELS:
                errors.append(f"{at}.label must be one of {', '.join(LABELS)}")
            elif field == "unknown" and label != "unknown":
                errors.append(f"{at} must be labelled unknown")
            for key in ("quote", "path", "link"):
                if key in answer and not is_text(answer[key]):
                    errors.append(f"{at}.{key} must be a non-blank string")
            if label == "verified":
                if not is_text(answer.get("quote")):
                    errors.append(f"{at} is verified and needs a non-blank quote")
                if not is_text(answer.get("path")):
                    errors.append(f"{at} is verified and needs a non-blank path")
            if is_text(answer.get("path")) and not relative_path(answer["path"]):
                errors.append(f"{at}.path must be relative to the repository root")
    return errors


def plan_problems(reply: dict) -> list[str]:
    """What is wrong with a plan reply's files and rests_on, when it has them: files a list of non-blank strings
    (the paths go overlap compares); rests_on a list, maybe empty, of objects of exactly step (an integer of 1 or
    more) and ids (a non-empty list of answer ids). A reply without either is not refused for it."""
    errors = []
    if "files" in reply and not (isinstance(reply["files"], list) and all(is_text(f) for f in reply["files"])):
        errors.append("files is not a list of repository paths")
    if "rests_on" not in reply:
        return errors
    if not isinstance(reply["rests_on"], list):
        return errors + ["rests_on must be a list"]
    for index, entry in enumerate(reply["rests_on"]):
        at = f"rests_on.{index}"
        if not isinstance(entry, dict) or set(entry) != {"step", "ids"}:
            errors.append(f"{at} must be an object with step and ids")
            continue
        if not (is_int(entry["step"]) and entry["step"] >= 1):
            errors.append(f"{at}.step {shown(entry['step'])} is not an integer of 1 or more")
        ids = entry["ids"]
        if not (isinstance(ids, list) and ids and all(isinstance(i, str) and ANSWER_ID.fullmatch(i) for i in ids)):
            errors.append(f"{at}.ids must be a non-empty list of answer ids")
    return errors


READINESS = ("ready", "ask", "blocked", "not-fit")
REFINE_CHECKS = ("sense", "motivation", "fit", "ambiguity", "blockers")
NEED_KINDS = ("decision", "fact", "prerequisite", "fit")
EVIDENCE = ("cited:", "ran:")


def refine_entries(reply: dict, field: str, keys: tuple[str, ...]) -> tuple[list[str], list[dict]]:
    """What is wrong with one of a refine reply's lists, each entry an object of exactly keys, each value one
    non-blank line whose evidence starts with cited: or ran:; and the entries that are well formed."""
    value = reply.get(field)
    if not isinstance(value, list):
        return [f"{field} must be a list"], []
    errors, good = [], []
    for index, entry in enumerate(value):
        at = f"{field}.{index}"
        if not isinstance(entry, dict) or set(entry) != set(keys):
            errors.append(f"{at} must be an object with {', '.join(keys)}")
            continue
        found = [f"{at}.{key} {problem}" for key in keys if (problem := text_problem(entry[key], ENTRY_MAX))]
        if not found and not any(entry["evidence"].startswith(mark) and entry["evidence"][len(mark):].strip()
                                 for mark in EVIDENCE):
            found.append(f"{at}.evidence must start with cited: or ran: and say what after it")
        errors += found
        if not found:
            good.append(entry)
    return errors, good


def refine_problems(reply: dict) -> list[str]:
    """What is wrong with a refine reply: checks holds each of REFINE_CHECKS once, its result ok or problem; needs
    and constraints are lists of entries with evidence, each need's kind one of NEED_KINDS; readiness is ready with
    no needs, else not-fit when a need is fit, else blocked when one is a prerequisite, else ask; and verdict is
    pass exactly when readiness is ready; a check finds a problem exactly when there are needs; not_checked is a
    list; and no field is outside the role's returns and scope_check."""
    known = {"readiness", "checks", "needs", "constraints", VERDICT, "not_checked", SCOPE_CHECK}
    errors = [f"unknown field {key}" for key in sorted(set(reply) - known)]
    if not isinstance(reply.get("not_checked"), list):
        errors.append("not_checked must be a list")
    else:
        errors += [f"not_checked[{index}] {problem}" for index, entry in enumerate(reply["not_checked"])
                   if (problem := text_problem(entry, ENTRY_MAX))]
    found, checks = refine_entries(reply, "checks", ("check", "result", "evidence"))
    errors += found
    names = [entry["check"] for entry in checks]
    errors += [f"checks: {entry['check']} is not one of {', '.join(REFINE_CHECKS)}" for entry in checks
               if entry["check"] not in REFINE_CHECKS]
    errors += [f"checks: {entry['check']} must be ok or problem" for entry in checks
               if entry["result"] not in ("ok", "problem")]
    if not errors:
        errors += [f"checks holds {name} twice" for name in twice(names)]
        errors += [f"checks has no entry for {name}" for name in REFINE_CHECKS if name not in names]
    if reply.get(VERDICT) not in VERDICTS:
        errors.append(f"verdict must be pass or fail, not {shown(reply.get(VERDICT))}")
    found, needs = refine_entries(reply, "needs", ("kind", "what", "evidence", "owner", "recommendation"))
    errors += found + [f"needs: {need['kind']} is not one of {', '.join(NEED_KINDS)}" for need in needs
                       if need["kind"] not in NEED_KINDS]
    errors += refine_entries(reply, "constraints", ("what", "evidence"))[0]
    readiness = reply.get("readiness")
    if readiness not in READINESS:
        return errors + [f"readiness must be one of {', '.join(READINESS)}, not {shown(readiness)}"]
    if errors:
        return errors
    kinds = {need["kind"] for need in needs}
    owed = ("ready" if not needs else "not-fit" if "fit" in kinds else "blocked" if "prerequisite" in kinds
            else "ask")
    if readiness != owed:
        errors.append(f"readiness is {readiness}, but its needs make it {owed}")
    if reply.get(VERDICT) in VERDICTS and (reply[VERDICT] == "pass") != (readiness == "ready"):
        errors.append(f"verdict is {reply[VERDICT]}, but readiness {readiness} makes it "
                      f"{'pass' if readiness == 'ready' else 'fail'}")
    problems = [entry["result"] for entry in checks].count("problem")
    if needs and not problems:
        errors.append("needs are listed, but no check found a problem")
    elif len(needs) < problems:
        errors.append(f"each check with a problem needs one entry in needs at least: {problems} problems, "
                      f"{len(needs)} needs")
    return errors


# Only competing proposals use structured steps and risks. Ordinary plans keep their existing contract.

GRAFT_FIELDS = ("steps", "risks", "checks", "signals", "questions")


def rubric_problems(reply):
    criteria = reply.get("rubric")
    if not isinstance(criteria, list) or not 3 <= len(criteria) <= 6:
        return ["rubric needs 3 to 6 criteria"]
    seen = set()
    for i, c in enumerate(criteria):
        if (not isinstance(c, dict) or set(c) != {"id", "text"} or not is_text(c["id"])
                or not ANSWER_ID.fullmatch(c["id"]) or c["id"] in seen):
            return [f"rubric.{i} needs a unique id and text"]
        if text_problem(c["text"], ENTRY_MAX) or len(c["text"]) < 20:
            return [f"rubric.{i}.text must be one line of 20 to {ENTRY_MAX} characters"]
        seen.add(c["id"])
    return []


def repo_path(value):
    return relative_path(value) and ".." not in Path(value).parts and not LINE_BREAKS.intersection(value)


def candidate_problems(reply):
    errors = plan_problems(reply)
    if errors:
        return errors
    for field in (*GRAFT_FIELDS, "files", "rests_on"):
        if not isinstance(reply.get(field), list):
            return [f"{field} must be a list"]
    steps = reply["steps"]
    if not steps or not all(repo_path(f) for f in reply["files"]):
        return ["give at least one step and repository paths in files"]
    files = set(reply["files"])
    for i, step in enumerate(steps):
        if (not isinstance(step, dict) or not is_int(step.get("n")) or step["n"] != i + 1
                or not is_text(step.get("title")) or not is_text(step.get("check"))):
            return [f"steps.{i} needs n {i + 1}, title and check"]
        paths = step.get("files")
        if not isinstance(paths, list) or not paths or not all(repo_path(p) and p in files for p in paths):
            return [f"steps.{i}.files must name repository paths in files"]
    for i, risk in enumerate(reply["risks"]):
        if not isinstance(risk, dict) or set(risk) != {"text", "guarded_by"} or not is_text(risk["text"]):
            return [f"risks.{i} needs text and guarded_by"]
        guards = risk["guarded_by"]
        if not isinstance(guards, list) or not guards or not all(is_int(g) and 1 <= g <= len(steps) for g in guards):
            return [f"risks.{i}.guarded_by must list existing step numbers"]
    if any(r["step"] > len(steps) for r in reply["rests_on"]):
        return ["rests_on names a missing step"]
    for field in ("checks", "signals", "questions"):
        if not all(is_text(entry) for entry in reply[field]):
            return [f"{field} entries must be non-blank strings"]
    return []


def judge_shape(reply):
    if not {"scores", "combinable", "base", "grafts", "divergence"} <= reply.keys():
        return ["judge requires scores, combinable, base, grafts and divergence"]
    if not isinstance(reply["scores"], list) or not isinstance(reply["grafts"], list):
        return ["scores and grafts must be lists"]
    if reply["combinable"] is True:
        if not is_int(reply["base"]) or reply["divergence"] is not None:
            return ["a merge needs a base plan number and null divergence"]
    elif reply["combinable"] is False:
        if reply["base"] is not None or reply["grafts"] or text_problem(reply["divergence"], ENTRY_MAX):
            return ["incompatible plans need null base, empty grafts and one line of divergence"]
    else:
        return ["combinable must be true or false"]
    for i, s in enumerate(reply["scores"]):
        if (not isinstance(s, dict) or set(s) != {"plan", "criterion", "score", "reason"}
                or not is_int(s["plan"]) or not is_text(s["criterion"]) or not ANSWER_ID.fullmatch(s["criterion"])
                or not is_int(s["score"]) or not 1 <= s["score"] <= 5 or text_problem(s["reason"], ENTRY_MAX)):
            return [f"scores.{i} needs plan, criterion, score from 1 to 5 and one line of reason"]
    for i, g in enumerate(reply["grafts"]):
        if (not isinstance(g, dict) or set(g) != {"from", "field", "index", "why"} or not is_int(g["from"])
                or g["field"] not in GRAFT_FIELDS or not is_int(g["index"]) or g["index"] < 0
                or text_problem(g["why"], ENTRY_MAX)):
            return [f"grafts.{i} needs from, field, zero-based index and one line of why"]
    return []


def reject_plan(problem):
    raise Refused(f"roles: {problem}; nothing was saved")


def merge_plans(root, count, verdict):
    ids = [c["id"] for c in read_reply(root / "rubric.json")["rubric"]]
    numbers = range(1, count + 1)
    missing = {(p, cid) for p in numbers for cid in ids}
    for s in verdict["scores"]:
        pair = (s["plan"], s["criterion"])
        if pair not in missing:
            reject_plan(f"unknown or duplicate score {pair}")
        missing.remove(pair)
    if missing:
        reject_plan(f"missing scores: {sorted(missing)}")
    if not verdict["combinable"]:
        return None
    if verdict["base"] not in numbers:
        reject_plan("base must name a candidate")
    plans = {p: read_reply(root / f"c{p}.json") for p in numbers}
    for p, plan in plans.items():
        if problems := candidate_problems(plan):
            reject_plan(f"plan {p}: {problems[0]}")
    merged = copy.deepcopy(plans[verdict["base"]])
    seen, positions = set(), {}
    # Resolve every destination first: a risk may depend on a later graft.
    for j, g in enumerate(verdict["grafts"]):
        p, field, i = g["from"], g["field"], g["index"]
        if p not in plans or p == verdict["base"] or i >= len(plans[p][field]):
            reject_plan(f"grafts.{j}: name an existing entry of another candidate")
        if (p, field, i) in seen:
            reject_plan(f"grafts.{j}: duplicate graft")
        seen.add((p, field, i))
        if field == "steps":
            positions[p, i + 1] = len(merged["steps"]) + len(positions) + 1

    risks = set()

    def add_risk(p, index, origin):
        if (p, index) in risks:
            return
        risk = plans[p]["risks"][index]
        for guard in risk["guarded_by"]:
            if (p, guard) not in positions:
                reject_plan(f"graft steps.{guard - 1} of plan {p} too, or leave {origin} out")
        guards = [positions[p, guard] for guard in risk["guarded_by"]]
        merged["risks"].append(dict(risk, guarded_by=guards))
        risks.add((p, index))

    for g in verdict["grafts"]:
        p, field, i = g["from"], g["field"], g["index"]
        source = plans[p]
        part = source[field][i]
        if field == "steps":
            n = positions[p, i + 1]
            merged["steps"].append(dict(part, n=n))
            merged["files"] = list(dict.fromkeys(merged["files"] + part["files"]))
            merged["rests_on"].extend(dict(r, step=n) for r in source["rests_on"] if r["step"] == i + 1)
            for index, risk in enumerate(source["risks"]):
                if i + 1 in risk["guarded_by"]:
                    add_risk(p, index, f"steps.{i}")
        elif field == "risks":
            add_risk(p, i, f"risks.{i}")
        else:
            merged[field].append(part)
    check = merged.get("scope_check")
    if isinstance(check, dict) and isinstance(check.get("findings"), list):
        # findings that name competition files stay in the conductor's findings.md, never in the published plan
        kept = [f for f in check["findings"] if not private_value(f, root)]
        merged["scope_check"] = dict(check, findings=kept,
                                     in_scope=not any(isinstance(f, dict) and f.get("class") == "blocking"
                                                      for f in kept))
    errors = reply_problems("plan", [], merged) + candidate_problems(merged)
    if errors:
        reject_plan(f"merged plan: {errors[0]}")
    if private_value(merged, root):
        reject_plan("the merged plan names a competition file or criterion")
    return merged


REPLY_RULES["plan_rubric"] = rubric_problems
REPLY_RULES["plan_judge"] = judge_shape
REPLY_RULES["situate"] = situate_problems
REPLY_RULES["plan"] = plan_problems
REPLY_RULES["refine"] = refine_problems


def labelled(reply: dict) -> bool:
    """Whether a saved situate reply has the shape this check reads: the four fields are lists of objects with id,
    text, and label. Any other reply was written before it, and holds nothing back."""
    return all(isinstance(reply.get(field), list) and all(isinstance(answer, dict) and ANSWER_KEYS[0] <= set(answer)
                                                          for answer in reply[field]) for field in SITUATE_FIELDS)


def stage_roles(entry: dict, name: str) -> list[str] | None:
    """The roles of the level's stage of that name, or None when the level has no such stage."""
    return next((stage["roles"] for stage in entry["stages"] if stage["stage"] == name), None)


def latest_replies(folder: Path, entry: dict, name: str) -> tuple[int, list[dict]] | None:
    """The highest n at which a role of the stage saved a reply, and the replies saved at that n, role by role in
    the stage's order; None when there is none."""
    found = [(role, latest_reply(folder, name, role)) for role in stage_roles(entry, name) or []]
    found = [(role, pair) for role, pair in found if pair is not None]
    if not found:
        return None
    n = max(pair[0] for _, pair in found)
    return n, [pair[1] for _, pair in found if pair[0] == n]


def situate_replies(folder: Path, entry: dict) -> tuple[int, list[dict]] | None:
    """The latest situate replies, when every one of them is labelled; one with the shape written before labels
    holds nothing back. A file that is not one JSON object is refused, naming it (latest_reply)."""
    found = latest_replies(folder, entry, "situate")
    return found if found is not None and all(labelled(reply) for reply in found[1]) else None


def quote_result(repo: Path, path, quote) -> tuple[str, str]:
    """verified when find_quote.py finds the quote once in that file of the repository, else unknown, with why."""
    if not is_text(quote):
        return "unknown", "no quote"
    root = repo.resolve()
    if not relative_path(path) or ".." in Path(path).parts:
        return "unknown", "not a file inside the repository"
    try:
        target = (root / path).resolve()
        inside = target.is_relative_to(root) and target.is_file()
    except (OSError, RuntimeError, ValueError):
        inside = False
    if not inside:
        return "unknown", "not a file inside the repository"
    try:
        result = subprocess.run([sys.executable, str(FIND_QUOTE), "--json", "--", quote, str(target)],
                                capture_output=True, encoding="utf-8", timeout=10)
    except subprocess.TimeoutExpired:
        return "unknown", "find_quote timed out"
    except OSError as error:
        return "unknown", f"find_quote could not run ({error})"
    if result.returncode == 0:
        return "verified", "found once"
    return "unknown", FIND_QUOTE_EXITS.get(result.returncode, f"find_quote exited {result.returncode}")


def one_line_text(value, most: int = ENTRY_MAX) -> str:
    """value as one line of valid Unicode, cut to most characters."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = "".join(" " if char in LINE_BREAKS else char for char in text)
    return text.encode("utf-8", "replace").decode("utf-8")[:most]


def judge(folder: Path, entry: dict, repo: Path, state: dict) -> dict:
    """Each answer of the latest situate replies with its result, and what holds the build back: every unknown, an
    id used twice, and an inferred answer the plan rests on (every inferred one when the latest plan reply has no
    rests_on list, or there is none). Answers the user cleared for that situate reply hold nothing back. inferred:
    the lines of the inferred answers left, for the alignment page."""
    try:
        found = situate_replies(folder, entry)
    except Refused as refusal:
        raise Refused(f"{refusal}; save the situate reply again, or roles.py reopen {state['item']} situate")
    if found is None:
        raise Refused("roles: no labelled situate reply is saved under stages/")
    situate_n, replies = found
    plans = latest_replies(folder, entry, "plan")
    plan_n = None if plans is None else plans[0]
    strict = plans is None or not all(isinstance(reply.get("rests_on"), list) for reply in plans[1])
    rests = set() if strict else {aid for reply in plans[1] for step in reply["rests_on"]
                                  if isinstance(step, dict) and isinstance(step.get("ids"), list)
                                  for aid in step["ids"] if isinstance(aid, str)}
    cleared = {entry_["id"] for entry_ in state["cleared"] if entry_["situate_n"] == situate_n}
    ids = [answer["id"] if isinstance(answer["id"], str) else one_line_text(answer["id"], 24)
           for reply in replies for field in SITUATE_FIELDS for answer in reply[field]]
    seen, doubled = set(ids), set(twice(ids))
    answers, blocking, inferred = [], [], []
    for reply in replies:
        for field in SITUATE_FIELDS:
            for answer in reply[field]:
                aid = answer["id"] if isinstance(answer["id"], str) else one_line_text(answer["id"], 24)
                label = answer["label"]
                if label == "verified" and is_text(answer.get("quote")) and is_text(answer.get("path")):
                    result, why = quote_result(repo, answer["path"], answer["quote"])
                elif label == "verified" and is_text(answer.get("link")):
                    result, why = "inferred", "backed only by a link"
                elif label == "verified":
                    result, why = "unknown", "verified with no quote and path"
                elif label == "inferred":
                    result, why = "inferred", "situate inferred it"
                elif label == "unknown":
                    result, why = "unknown", "situate left it open"
                else:
                    result, why = "unknown", f"its label is not one of {', '.join(LABELS)}"
                if aid in doubled:
                    result, why = "unknown", "id used twice"
                answers.append({"id": aid, "field": field, "label": label, "result": result, "why": why})
                holds = result == "unknown" or (result == "inferred" and (strict or aid in rests))
                if result == "inferred" and holds:
                    why = "the plan rests on it" if not strict else "the plan does not say what it rests on"
                if aid in cleared:
                    continue
                if holds:
                    blocking.append({"id": aid, "field": field, "result": result, "why": why})
                elif result == "inferred":
                    inferred.append(one_line_text(f"{aid} ({field}): {one_line_text(answer['text'])}"))
    blocking += [{"id": aid, "field": "rests_on", "result": "unknown",
                  "why": "the plan rests on it and situate has no such answer"}
                 for aid in sorted(rests - seen - cleared)]
    return {"situate_n": situate_n, "plan_n": plan_n, "answers": answers, "blocking": blocking,
            "inferred": inferred}


def confidence_due(entry: dict, state: dict, folder: Path) -> tuple[int | None, int | None] | None:
    """The latest situate and plan n when the confidence check is due: the level has a stage named situate, it is
    done, its latest replies are labelled, and no pass was recorded for those two n (null for no plan reply). A
    situate reply that cannot be read is due as (None, None), which no pass matches."""
    if stage_roles(entry, "situate") is None or "situate" not in {done["stage"] for done in state["done"]}:
        return None
    try:
        found = situate_replies(folder, entry)
    except Refused:
        return None, None  # unreadable: due, and the check names the file
    if found is None:
        return None
    plans = latest_replies(folder, entry, "plan")
    now_n = (found[0], None if plans is None else plans[0])
    passed = state["confidence"]
    return None if passed is not None and (passed["situate_n"], passed["plan_n"]) == now_n else now_n


def command_confidence(args) -> dict:
    note = one_line(args.note)
    if args.clear and args.by != "user":
        raise Refused("roles: --clear needs --by user: only the user clears an answer")
    if not args.clear and (args.by is not None or args.note is not None):
        raise Refused("roles: --by and --note go with --clear")
    repo = resolved(args.repo)
    if not repo.is_dir():
        raise Refused(f"roles: --repo {args.repo} is not a folder")
    with changing(args) as (data, raw, base, folder, state, profile):
        step = next_step(data, raw, base, state, folder, profile)
        if step["action"] != "confidence":
            raise Refused(f"roles: {expected(step)}; the confidence check is not due")
        entry = data["levels"][str(state["level"])]
        found = judge(folder, entry, repo, state)
        if args.clear:
            open_ids = {block["id"] for block in found["blocking"]}
            stray = [aid for aid in dict.fromkeys(args.clear) if aid not in open_ids]
            if stray:
                raise Refused(f"roles: {', '.join(stray)} is not open; open now: "
                              f"{', '.join(sorted(open_ids)) or 'none'}; nothing was written")
            for aid in dict.fromkeys(args.clear):
                state["cleared"].append({"id": aid, "situate_n": found["situate_n"], "by": "user", "at": now(),
                                         **({"note": note} if note else {})})
                log(state, f"cleared {aid} by user", note)
            found = judge(folder, entry, repo, state)
        if found["blocking"]:
            if args.clear:
                write_state(folder, state)
            lines = [f"roles: {args.item}: {block['id']} ({block['field']}) is {block['result']}: {block['why']}"
                     for block in found["blocking"]]
            raise Refused("\n".join(lines + [
                f"roles: {args.item}: the build waits until each is settled: the user's answer in "
                f"stages/decisions.md, then roles.py confidence {args.item} --repo <repo> --clear <id> --by user "
                f"--note <their answer in one line>; or roles.py reopen {args.item} situate"]))
        record = {"at": now(), "situate_n": found["situate_n"], "plan_n": found["plan_n"],
                  "inferred": found["inferred"]}
        if confidence_problems(record):
            raise Refused(f"roles: {'; '.join(confidence_problems(record))}; nothing was written")
        state["confidence"] = record
        log(state, "confidence passed")
        write_state(folder, state)
        after = next_step(data, raw, base, state, folder, profile)
    return {"item": args.item, "passed": True, "situate_n": found["situate_n"], "plan_n": found["plan_n"],
            "answers": found["answers"], "inferred": found["inferred"], "next": after}


def resolved(folder: str) -> Path:
    try:
        return Path(folder).expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as error:
        raise Refused(f"roles: the folder {folder} cannot be used ({error})")


def main_checkout_place(here: Path) -> Path | None:
    """Where here sits in the main checkout when here is inside a linked git worktree: the same folder below the
    parent of git's common dir. None without git, outside a repository, or in the main checkout itself."""
    try:
        result = subprocess.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--show-toplevel",
                                 "--git-common-dir"], capture_output=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    lines = result.stdout.splitlines()
    if result.returncode != 0 or len(lines) != 2:
        return None
    try:
        top, main = Path(lines[0]).resolve(), Path(lines[1]).resolve().parent
        return None if main == top else main / here.relative_to(top)
    except (OSError, RuntimeError, ValueError):
        return None


def broken_profiles(profiles: dict, data: dict, base: Path) -> list[dict]:
    """Each profile with errors, as {name, errors}, names sorted; base is the map's folder."""
    found = []
    for name in sorted(profiles):
        try:
            errors = profiles_problems({name: profiles[name]}, data, base)
        except RecursionError:
            errors = [f"profiles.{name}: nested too deep"]
        found += [{"name": name, "errors": errors}] if errors else []
    return found


def picked(profiles: dict, names: list[str], cwd: str, broken: list[dict]) -> dict:
    """What profile pick prints: of the profiles without errors (names), every one whose only_in holds the folder
    (or its place in the main checkout) or a folder above it, and the one whose matching folder is deepest, None
    with none or a tie; and the profiles left out for their errors (broken)."""
    here = resolved(cwd)
    places = [here, *filter(None, [main_checkout_place(here)])]
    depth = {}
    for name in names:
        for folder in map(resolved, profiles[name].get("only_in", [])):
            if any(place == folder or folder in place.parents for place in places):
                depth[name] = max(depth.get(name, 0), len(folder.parts))
    matches = [name for name in names if name in depth]
    deepest = [name for name in matches if depth[name] == max(depth.values())]
    return {"pick": deepest[0] if len(deepest) == 1 else None, "matches": matches, "choices": [DEFAULT, *names],
            "broken": broken}


def read_candidate(raw: bytes) -> tuple[object, list[str]]:
    """The candidate profile on stdin for profile try, or why it cannot be read."""
    if len(raw) > STDIN_MAX:
        return None, [f"stdin holds more than {STDIN_MAX} bytes"]
    if not raw.strip():
        return None, ["profile try reads one JSON object on stdin, and stdin is empty"]
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates), []
    except RecursionError:
        return None, ["stdin is nested too deep"]
    except UnicodeDecodeError as error:
        return None, [f"stdin is not UTF-8 ({error.reason})"]
    except ValueError as error:
        return None, [f"stdin is not JSON ({error})"]


def command_profile(args) -> dict:
    data, path, profiles = read_map(args.map, every_profile=args.verb == "list")
    names = sorted(profiles)
    if args.verb == "list":
        return {"profiles": [{"name": name, "only_in": profiles[name].get("only_in", [])} for name in names],
                "default": True}
    if args.verb == "show":
        profiled, profile = use_profile(data, profiles, args.name, path.parent)
        return {"name": args.name, "profile": profile,
                "levels": [listed(profiled, level, None, False, args.name, profile) for level in range(1, 6)]}
    if args.verb == "try":
        candidate, errors = read_candidate(sys.stdin.buffer.read(STDIN_MAX + 1))
        try:
            errors = errors or profiles_problems({args.name: candidate}, data, path.parent)
        except RecursionError:
            errors = ["stdin is nested too deep"]
        levels = None if errors else [listed(apply_profile(data, candidate), level, None, False, args.name,
                                             candidate) for level in range(1, 6)]
        return {"ok": not errors, "errors": errors, "levels": levels}
    broken = broken_profiles(profiles, data, path.parent)
    left_out = {entry["name"] for entry in broken}
    return picked(profiles, [name for name in names if name not in left_out], args.cwd, broken)


# Go runs: what /jsmd orchestrate go runs, several at once (one per chat), each in <state_dir>/go/<run>.json.

GO_FILE = "go.json"  # a run opened before runs had ids; it is read as one of the open runs
GO_DIR = "go"
GO_LOCK = ".go.lock"
RUN_ID = re.compile(r"\d{4}-\d{2}-\d{2}T\d{6}Z(-[1-9][0-9]*)?")
GO_KEYS = {"items", "profile", "opened_at", "waits", "failures_in_row", "results"}
GO_LIMITS = {"max_minutes": 240, "breaker": 3}  # go_on.limits in the settings, and their defaults
RESULTS = ("ok", "failed", "dropped")
BOXES = ("plan", "refine", "review")  # the box of a question a run keeps with go ask
ASK_KEYS = {"n", "item", "box", "text", "asked_at", "answer", "answered_at"}
# keys a run written before them lacks, and what that run reads as (a copy of it: no two runs share a list)
GO_LATER = {"asks": [], "parked": {}}
GO_OPTIONAL = {"builds", "max_minutes", "transcripts", *GO_LATER}
SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
BUILD_KEYS = {"dir", "request", "at"}  # a claim in builds: the item's --dir, its --request, and when it was granted
TAG = re.compile(r"\[(NEW|MODIFY|DELETE)\]")  # the tag a ticket's ## Touches puts before a path
TOUCHES = "## Touches"


EXTENSION = r"\.[A-Za-z]\w*(?::[0-9]+(?:-[0-9]+)?)?"  # a file's extension, with the :line that may follow it


def touched(entry: str, listed: bool = False) -> str | None:
    """A path named in a plan's files (`listed`) or a ## Touches line, in the one form go overlap compares: no
    bullet, tag, backticks, reason, or :line, / as the separator, normalised, no trailing /. '' for the repository
    root; None for an entry that names nothing. A path in backticks, or one with no space, is exact. An entry of a
    plan's files is the path, spaces included; only words after its extension are dropped. A ## Touches line with a
    space and no backticks cannot tell a path from a path and a symbol, so it is read up to the first space. Where
    words were dropped, or a colon cut a plan's entry or a reason that names a path, the result ends in *, a
    prefix: it overlaps every path that starts with it, so no reading of the entry is left out."""
    text = re.sub(r"^-(\s+|$)", "", entry.strip()).strip()
    if match := TAG.match(text):
        text = text[match.end():].strip()
    prefix = False
    if text.startswith("`"):
        text = text[1:].split("`", 1)[0]
    else:
        full = text
        whole, reason = (re.split(r":\s", text, maxsplit=1) + [""])[:2]
        whole, reason = whole.strip(), reason.strip()
        if listed:
            text = re.sub(rf"({EXTENSION})\s[^/\\.]*$", r"\1", whole)
        else:
            text = re.split(r"\s", whole, maxsplit=1)[0]
        # a plan's entry has no reason, and a reason that names a path may be the rest of this one
        prefix = text != whole or bool(reason and (listed or re.search(rf"[/\\]|{EXTENSION}", reason)))
        # before the cut a .. climbs wherever it stands; past it, only one that starts a component of the entry read
        # whole, which a reason's `from ../lib` does not
        if prefix and (".." in re.split(r"[/\\:\s]", whole)
                       or any(re.split(r"[:\s]", part)[0] == ".." for part in re.split(r"[/\\]", full))):
            text, prefix = ".", False  # a .. past the cut may climb anywhere: the whole repository
    text = re.sub(r"(:[0-9]+(-[0-9]+)?)?:?$", "", text.strip("`").replace("\\", "/"))
    if not text.strip():
        return None
    text = posixpath.normpath(text)
    if text == ".":
        return ""
    return text.removeprefix("./") + ("*" if prefix else "")


def listed_paths(entry: str) -> list[str]:
    """What an entry of a plan's files claims: touched(), and the path before each " (" too, since a note, as (new)
    or (moved from b/y.py), may follow a path whose own name holds one. Only added, so no reading of the entry is
    lost."""
    found = [touched(entry, listed=True)]
    for note in re.finditer(r"\s+\(", entry):
        if (path := touched(entry[:note.start()], listed=True)) is not None:  # "" is the repository root
            found.append(path)
    return [path for path in found if path is not None]


def overlaps(one: str, other: str) -> bool:
    """Whether two touched paths name a file in common: the same path, or a folder and a path inside it. The
    repository root ('') holds every path. A path that ends in * is a prefix: it also overlaps what starts with it."""
    loose = [path.endswith("*") for path in (one, other)]
    one, other = one.rstrip("*").rstrip("/"), other.rstrip("*").rstrip("/")
    if one == other or not one or not other or other.startswith(one + "/") or one.startswith(other + "/"):
        return True
    return (loose[0] and other.startswith(one)) or (loose[1] and one.startswith(other))


def shared(ones: list[str], others: list[str]) -> list[str]:
    """The paths both lists touch, sorted: of each overlapping pair, the deeper one."""
    found = {max(one.rstrip("/"), other.rstrip("/"), key=len) for one in ones for other in others
             if overlaps(one, other)}
    return sorted(found)


def plan_roles(raw: dict) -> list[str]:
    """Every role some level of the map (without a profile) runs at a stage named plan."""
    return sorted({role for entry in raw["levels"].values() for stage in entry["stages"] if stage["stage"] == "plan"
                   for role in stage["roles"]})


def touches_of(request: Path) -> list[str]:
    """The lines of the request's ## Touches section that are "- " bullets (a --- rule is not); none when the file
    is missing."""
    try:
        lines = request.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    if TOUCHES not in [line.strip() for line in lines]:
        return []
    start = [line.strip() for line in lines].index(TOUCHES) + 1
    found = []
    for line in lines[start:]:
        if line.startswith("#"):
            break
        if line.strip().startswith("- "):
            found.append(line)
    return found


def item_files(folder: Path, raw: dict, request: Path | None) -> tuple[list[str] | None, str | None]:
    """The paths the item touches, read now: the union of the files of its latest plan reply (highest n, every plan
    role saved at it) and the ## Touches of its request (default <folder>/stages/request.md). None, with why, when
    it must wait for every other build: a latest plan reply that is not one JSON object, a plan's files that are
    not a list of paths, a request that cannot be read, an entry that names the whole repository, or no path at
    all."""
    found = []
    for role in plan_roles(raw):
        try:
            latest = latest_reply(folder, "plan", role)
        except Refused:
            shape = re.compile(rf"([0-9]+)-plan-{re.escape(role)}\.json")
            name = max((int(match.group(1)), path.name) for path in (folder / "stages").glob("*.json")
                       if (match := shape.fullmatch(path.name)))[1]
            return None, f"its plan reply {name} is not one JSON object"
        if latest is not None:
            found.append(latest)
    paths = set()
    top = max((n for n, _ in found), default=None)
    for n, reply in found:
        if n != top or "files" not in reply:
            continue
        files = reply["files"]
        if not (isinstance(files, list) and all(isinstance(entry, str) for entry in files)):
            return None, "its plan's files are not a list of paths"
        for entry in files:
            claimed = listed_paths(entry)
            if "" in claimed:
                return None, "its plan names the whole repository"
            paths.update(claimed)
    try:
        lines = touches_of(request or folder / "stages" / "request.md")
    except (OSError, UnicodeDecodeError):
        return None, "its request cannot be read"
    for entry in lines:
        path = touched(entry)
        if path == "":
            return None, "its Touches names the whole repository"
        if path is not None:
            paths.add(path)
    return (sorted(paths), None) if paths else (None, "names no files")


def is_time(value) -> bool:
    try:
        moment(value)
    except (TypeError, ValueError):
        return False
    return True


def go_problems(record) -> list[str]:
    """What is wrong with a parsed run file; empty when it can be used."""
    if not isinstance(record, dict) or not GO_KEYS <= set(record) <= GO_KEYS | GO_OPTIONAL:
        return [f"not an object with exactly {', '.join(sorted(GO_KEYS))}, and optionally "
                f"{', '.join(sorted(GO_OPTIONAL))}"]
    errors = []
    items = record["items"]
    if not isinstance(items, list) or not items or not all(isinstance(i, str) and ITEM_ID.fullmatch(i) for i in items):
        errors.append("items is not a non-empty list of item ids")
        items = []
    elif twice(items):
        errors.append(f"items holds {', '.join(twice(items))} twice")
    named = record["profile"]
    if named is not None and not (isinstance(named, str) and PROFILE_NAME.fullmatch(named) and named != DEFAULT):
        errors.append(f"profile {shown(named)} is neither null nor a profile name")
    if not is_time(record["opened_at"]):
        errors.append(f"opened_at {shown(record['opened_at'])} is not a time")
    waits = record["waits"]
    if not isinstance(waits, list):
        errors.append("waits is not a list")
        waits = []
    for index, wait in enumerate(waits):
        if (not isinstance(wait, dict) or set(wait) != {"start", "end"} or not is_time(wait["start"])
                or not (wait["end"] is None or is_time(wait["end"]))
                or (wait["end"] is None and index != len(waits) - 1)):
            errors.append(f"waits.{index} is not {{start, end}} with times, end null only on the last")
    if not (is_int(record["failures_in_row"]) and record["failures_in_row"] >= 0):
        errors.append(f"failures_in_row {shown(record['failures_in_row'])} is not an integer of 0 or more")
    results = record["results"]
    if not isinstance(results, dict) or not all(item in items and value in RESULTS for item, value in results.items()):
        errors.append("results is not an object from the run's items to ok, failed, or dropped")
    builds = record.get("builds", {})
    if not isinstance(builds, dict) or not all(
            item in items and isinstance(claim, dict) and set(claim) == BUILD_KEYS and is_time(claim["at"])
            and all(claim[key] is None or (is_text(claim[key]) and Path(claim[key]).is_absolute())
                    for key in ("dir", "request")) for item, claim in builds.items()):
        errors.append("builds is not an object from the run's items to {dir, request, at}")
    if "max_minutes" in record and not (is_int(record["max_minutes"]) and record["max_minutes"] >= 1):
        errors.append(f"max_minutes {shown(record['max_minutes'])} is not an integer of 1 or more")
    asks = record.get("asks", [])
    if not isinstance(asks, list):
        errors.append("asks is not a list")
        asks = []
    for index, ask in enumerate(asks):
        if not (isinstance(ask, dict) and set(ask) == ASK_KEYS and is_int(ask["n"]) and ask["n"] == index + 1
                and (ask["item"] is None or isinstance(ask["item"], str) and ITEM_ID.fullmatch(ask["item"]))
                and ask["box"] in BOXES
                and is_text(ask["text"]) and is_time(ask["asked_at"])
                and (ask["answer"] is None if ask["answered_at"] is None
                     else is_text(ask["answer"]) and is_time(ask["answered_at"]))):
            errors.append(f"asks.{index} is not {{n, item, box, text, asked_at, answer, answered_at}} numbered "
                          f"{index + 1} from 1, for an item id or null and a box of {', '.join(BOXES[:-1])} or "
                          f"{BOXES[-1]}, answered_at a time exactly when answer is set")
    transcripts = record.get("transcripts", [])
    if not isinstance(transcripts, list) or not all(
            isinstance(entry, dict) and set(entry) == {"path", "at"} and is_time(entry["at"])
            and is_text(entry["path"]) and Path(entry["path"]).is_absolute() for entry in transcripts):
        errors.append("transcripts is not a list of {path, at} with absolute paths and times")
    parked = record.get("parked", {})
    if not isinstance(parked, dict) or not all(item in items and is_text(reason) for item, reason in parked.items()):
        errors.append("parked is not an object from the run's items to non-blank reasons")
    elif isinstance(results, dict) and any(item in results for item in parked):
        errors.append(f"parked and results both hold {', '.join(item for item in parked if item in results)}")
    return errors


def read_go_file(path: Path) -> dict:
    """A run's checked record. A file that cannot be used stops here."""
    record, errors = load(path)
    if not errors:
        try:
            errors = [f"{path}: {error}" for error in go_problems(record)]
        except RecursionError:
            errors = [f"{path}: nested too deep"]
    if errors:
        raise Refused("\n".join(f"roles: {error}; the file is left as it is" for error in errors))
    for key, value in GO_LATER.items():
        record.setdefault(key, copy.deepcopy(value))
    return record


def write_go(path: Path, record: dict) -> None:
    """Write a run's record, checked first: a record read_go_file would refuse is never written, since one bad
    run file stops every go verb of every chat."""
    errors = go_problems(record)
    if errors:
        raise Refused("\n".join(f"roles: {path}: {error}; nothing was written" for error in errors))
    write_state(path.parent, record, path.name)


def run_id(opened_at: str) -> str:
    return opened_at.replace(":", "")


def open_runs(folder: Path) -> dict:
    """Every open run, {id: (path, record)}, oldest first."""
    found = {}
    legacy = folder / GO_FILE
    if legacy.exists() or legacy.is_symlink():
        record = read_go_file(legacy)
        found[run_id(record["opened_at"])] = (legacy, record)
    runs = folder / GO_DIR
    if runs.is_dir():
        for path in sorted(runs.glob("*.json")):
            if RUN_ID.fullmatch(path.stem):
                found[path.stem] = (path, read_go_file(path))
    return dict(sorted(found.items(), key=lambda pair: (pair[1][1]["opened_at"], pair[0])))


def new_run_id(folder: Path, opened_at: str, taken: dict) -> str:
    """The run's id: opened_at with the colons left out, and -2, -3... when an open or closed run has it."""
    base = run_id(opened_at)
    rid, n = base, 1
    while rid in taken or (folder / f"go-{rid}.json").exists():
        n += 1
        rid = f"{base}-{n}"
    return rid


def go_limits() -> dict:
    """go_on.limits.max_minutes and breaker from the settings, each default when unset."""
    found = config_get("go_on.limits")
    found = found if isinstance(found, dict) else {}
    limits = {}
    for key, default in GO_LIMITS.items():
        value = found.get(key, default)
        if not (is_int(value) and value >= 1):
            raise Refused(f"roles: go_on.limits.{key} must be an integer of 1 or more, not {shown(value)}")
        limits[key] = value
    return limits


def session_transcript(given: str | None) -> str | None:
    """The managing session's transcript: --transcript/--path when given (it must exist), else Claude Code's, found by
    the exact CLAUDE_CODE_SESSION_ID under $CLAUDE_CONFIG_DIR (default ~/.claude)/projects; None when neither."""
    if given is not None:
        path = Path(given).expanduser().resolve()
        if not path.is_file():
            raise Refused(f"roles: {given}: no such file")
        return str(path)
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not SESSION_ID.fullmatch(sid):
        return None
    root = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "projects"
    found = [path for path in root.glob(f"*/{sid}.jsonl") if path.is_file()]
    return str(found[0].resolve()) if len(found) == 1 else None


def go_shown(rid: str, record: dict) -> dict:
    """What go show --run prints for the run."""
    at = moment(now())
    seconds = (at - moment(record["opened_at"])).total_seconds()
    for wait in record["waits"]:
        seconds -= ((moment(wait["end"]) if wait["end"] else at) - moment(wait["start"])).total_seconds()
    minutes = max(int(seconds // 60), 0)
    own = record.get("max_minutes")
    limits = go_limits()
    most = own if own is not None else limits["max_minutes"]
    stop = ("minutes" if minutes > most
            else "breaker" if record["failures_in_row"] >= limits["breaker"] else None)
    waiting = bool(record["waits"]) and record["waits"][-1]["end"] is None
    shown = {"id": rid, "run": record, "minutes_worked": minutes, "waiting": waiting, "stop": stop,
             "limit": {"max_minutes": most, "from": "run" if own is not None else "settings"}}
    if record.get("transcripts"):
        shown["transcripts"] = [{**entry, "exists": Path(entry["path"]).is_file()} for entry in record["transcripts"]]
    return shown


def named_run(runs: dict, rid: str | None) -> str:
    """The id --run names, refused when it is missing or no open run has it."""
    listed = ", ".join(runs) or "none"
    if rid is None:
        raise Refused(f"roles: --run ID names the run; open runs: {listed}")
    if rid not in runs:
        raise Refused(f"roles: no go run {rid} is open; open runs: {listed}")
    return rid


def run_item(record: dict, item: str) -> None:
    """Refused when item is not one of the run's items."""
    if item not in record["items"]:
        raise Refused(f"roles: {item} is not an item of the run; its items: {', '.join(record['items'])}")


def worktrees_used(cwd: str) -> bool:
    """Whether git.worktree.use, as config.py git prints it for cwd, is not never; no git section, no worktree, or
    no use in it, and no settings file, all mean never. Any other failure stops, as config_get does."""
    result = config_run("git", "--cwd", cwd)
    if result.returncode != 0:
        if absent(result):
            return False
        sys.exit(f"roles: the settings could not be read (git):\n{result.stderr.strip()}")
    habits = json.loads(result.stdout)
    worktree = habits.get("worktree") if isinstance(habits, dict) else None
    return isinstance(worktree, dict) and worktree.get("use", "never") != "never"


def on_build(step: dict) -> bool:
    return step["action"] == "run" and step["stage"] == "build"


def who_why(item: str, reason: str) -> str:
    """item_files' reason said of the item: "<item>'s plan ..." for one that starts with its, else "<item> ..."."""
    return f"{item}'s {reason.removeprefix('its ')}" if reason.startswith("its ") else f"{item} {reason}"


def go_overlap(args, record: dict) -> tuple[dict, bool]:
    """Whether args.item may start its build beside the run's other builds, and whether the record changed. Serial
    (the run's profile has parallel false or max_parallel 1, or worktrees are not used): yes, and nothing is
    recorded. Else the item's own claim goes first; it waits on each other item that holds a claim, has no
    result and is not parked, is still at build, and touches a path it touches (or either side names no path it
    can compare); with none, it claims its build in builds."""
    run_item(record, args.item)
    if args.item in record["parked"]:
        raise Refused(f"roles: {args.item} is parked in the run; go unpark it before its build")
    raw, path, profiles = read_map(args.map)
    step = item_next(argparse.Namespace(item=args.item, dir=args.dir, profile=None), raw, path, profiles)
    if not on_build(step):
        raise Refused(f"roles: {expected(step)}, not go overlap")
    _, profile = use_profile(raw, profiles, record["profile"], path.parent)
    settings = {**PARALLEL, **{key: profile[key] for key in PARALLEL if key in profile}}
    answer = {"item": args.item, "build": True, "parallel": True, "waits_on": [], "line": None}
    if not settings["parallel"] or settings["max_parallel"] == 1 or not worktrees_used(args.cwd):
        return {**answer, "parallel": False}, False
    builds = record.get("builds", {})
    changed = builds.pop(args.item, None) is not None
    request = Path(args.request).expanduser() if args.request else None
    mine, my_reason = item_files(item_folder(args.item, args.dir, create=False), raw, request)
    for other, claim in builds.items():
        if other in record["results"] or other in record["parked"]:
            continue
        if not on_build(item_next(argparse.Namespace(item=other, dir=claim["dir"], profile=None), raw, path,
                                  profiles)):
            continue
        theirs, their_reason = item_files(item_folder(other, claim["dir"], create=False), raw,
                                          Path(claim["request"]) if claim["request"] else None)
        both = shared(mine, theirs) if mine is not None and theirs is not None else []
        if mine is None:
            reason = who_why(args.item, my_reason)
        elif theirs is None:
            reason = who_why(other, their_reason)
        elif both:
            reason = f"both touch {', '.join(both)}"
        else:
            continue
        answer["waits_on"].append({"item": other, "files": both, "reason": reason})
    if answer["waits_on"]:
        first = answer["waits_on"][0]
        answer.update(build=False, line=f"{args.item} waits for {first['item']}: {first['reason']}")
    else:
        builds[args.item] = {"dir": str(Path(args.dir).expanduser().resolve()) if args.dir else None,
                             "request": str(request.resolve()) if request else None, "at": now()}
        changed = True
    if builds:
        record["builds"] = builds
    else:
        record.pop("builds", None)
    return answer, changed


def command_go(args) -> dict:
    folder = state_dir()
    if args.verb == "show":
        runs = open_runs(folder) if folder.is_dir() else {}
        if args.run is None:
            return {"runs": [go_shown(rid, record) for rid, (_, record) in runs.items()]}
        rid = named_run(runs, args.run)
        return go_shown(rid, runs[rid][1])
    if args.verb == "open":
        raw, path, profiles = read_map(args.map)
        use_profile(raw, profiles, args.profile, path.parent)
        bad = [item for item in args.items if not ITEM_ID.fullmatch(item)]
        if bad:
            raise Refused(f"roles: {bad[0]!r} is not an item id")
        if twice(args.items):
            raise Refused(f"roles: {twice(args.items)[0]!r} is given twice")
        if args.max_minutes is not None and args.max_minutes < 1:
            raise Refused(f"roles: --max-minutes must be an integer of 1 or more, not {args.max_minutes}")
        session = session_transcript(args.transcript)
        make_folder(folder / GO_DIR, "the go runs folder")
    else:
        if args.verb == "add" and not ITEM_ID.fullmatch(args.item):
            raise Refused(f"roles: {args.item!r} is not an item id")
        if not folder.is_dir():
            named_run({}, args.run)
    with state_lock(folder, GO_LOCK):
        runs = open_runs(folder)
        if args.verb == "add":
            named_run(runs, args.run)
        if args.verb in ("open", "add"):
            given = args.items if args.verb == "open" else [args.item]
            for rid, (_, record) in runs.items():
                shared = [item for item in given if item in record["items"]]
                if shared:
                    raise Refused(f"roles: {', '.join(shared)} already in the open go run {rid}; leave "
                                  f"{'it' if len(shared) == 1 else 'them'} out or go close that run")
        if args.verb == "open":
            record = {"items": args.items, "profile": profile_name(args.profile), "opened_at": now(), "waits": [],
                      "failures_in_row": 0, "results": {}, "asks": [], "parked": {}}
            if args.max_minutes is not None:
                record["max_minutes"] = args.max_minutes
            if session:
                record["transcripts"] = [{"path": session, "at": record["opened_at"]}]
            rid = new_run_id(folder, record["opened_at"], runs)
            path = folder / GO_DIR / f"{rid}.json"
        else:
            rid = named_run(runs, args.run)
            path, record = runs[rid]
        if args.verb == "overlap":
            answer, changed = go_overlap(args, record)
            if changed:
                write_go(path, record)
            return answer
        if args.verb == "close":
            target = folder / f"go-{rid}.json"
            if target.exists():
                raise Refused(f"roles: {target} already exists; {path} is left as it is")
            os.replace(path, target)
            return {"id": rid, "run": None, "closed": str(target)}
        if args.verb == "wait":
            if record["waits"] and record["waits"][-1]["end"] is None:
                raise Refused(f"roles: the run already waits on the user since {record['waits'][-1]['start']}")
            record["waits"].append({"start": now(), "end": None})
        elif args.verb == "resume":
            if not record["waits"] or record["waits"][-1]["end"] is not None:
                raise Refused("roles: the run is not waiting on the user; go wait starts a wait")
            record["waits"][-1]["end"] = now()
        elif args.verb == "add":
            record["items"].append(args.item)
        elif args.verb == "extend":
            if args.minutes is None and not args.reset_breaker:
                raise Refused("roles: go extend needs --minutes N, --reset-breaker, or both")
            if args.minutes is not None:
                if args.minutes < 1:
                    raise Refused(f"roles: --minutes must be an integer of 1 or more, not {args.minutes}")
                shown = go_shown(rid, record)
                record["max_minutes"] = max(shown["limit"]["max_minutes"], shown["minutes_worked"]) + args.minutes
            if args.reset_breaker:
                record["failures_in_row"] = 0
        elif args.verb == "ask":
            if args.item is not None and not ITEM_ID.fullmatch(args.item):
                raise Refused(f"roles: {args.item!r} is not an item id")
            if not is_text(args.text):
                raise Refused("roles: go ask needs --text, a non-blank line")
            record["asks"].append({"n": len(record["asks"]) + 1, "item": args.item, "box": args.box,
                                   "text": args.text, "asked_at": now(), "answer": None, "answered_at": None})
        elif args.verb == "answer":
            asks = record["asks"]
            if not is_text(args.text):
                raise Refused("roles: go answer needs --text, a non-blank line")
            if not 1 <= args.n <= len(asks):
                raise Refused(f"roles: no question {args.n} in the run; its questions: "
                              f"{', '.join(str(ask['n']) for ask in asks) or 'none'}")
            if asks[args.n - 1]["answer"] is not None:
                raise Refused(f"roles: question {args.n} is already answered")
            asks[args.n - 1].update(answer=args.text, answered_at=now())
        elif args.verb == "transcript":
            session = session_transcript(args.path)
            if session is None:
                raise Refused("roles: no transcript found for this session: pass --path, the path your harness gives "
                              "for its own transcript")
            if session in [entry["path"] for entry in record.get("transcripts", [])]:
                return {**go_shown(rid, record), "recorded": False}
            record.setdefault("transcripts", []).append({"path": session, "at": now()})
            write_go(path, record)
            return {**go_shown(rid, record), "recorded": True}
        elif args.verb == "unpark":
            run_item(record, args.item)
            if args.item not in record["parked"]:
                raise Refused(f"roles: {args.item} is not parked in the run; parked: "
                              f"{', '.join(record['parked']) or 'none'}")
            del record["parked"][args.item]
        elif args.verb == "result":
            run_item(record, args.item)
            if args.result == "parked":
                if not is_text(args.reason):
                    raise Refused("roles: go result parked needs --reason, a non-blank line")
                record["parked"][args.item] = args.reason
                record["results"].pop(args.item, None)
            else:
                if args.reason is not None:
                    raise Refused("roles: --reason goes only with parked")
                record["parked"].pop(args.item, None)
                record["results"][args.item] = args.result
                if args.result != "dropped":
                    record["failures_in_row"] = record["failures_in_row"] + 1 if args.result == "failed" else 0
        write_go(path, record)
        return go_shown(rid, record)


def repository_root(folder: Path) -> Path:
    """The main checkout's root of the repository holding folder, also from a linked worktree; folder itself outside
    a repository, or when git cannot say where the main checkout is (a separate git dir)."""
    try:
        found = subprocess.run(["git", "-C", str(folder), "rev-parse", "--path-format=absolute", "--show-toplevel",
                                "--git-dir", "--git-common-dir"], capture_output=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return folder
    lines = found.stdout.splitlines()
    if found.returncode != 0 or len(lines) != 3:
        return folder
    top, git_dir, common = (Path(line).resolve() for line in lines)
    if common.name == ".git":
        return common.parent
    return top if git_dir == common else folder


def command_run_id(args) -> dict:
    """run-id: the repository folder's name made id-safe, 8 hex digits of its resolved path's SHA-256, and the id."""
    if not ITEM_ID.fullmatch(args.id):
        raise Refused(f"roles: {args.id!r} is not an item id")
    try:
        root = Path(args.repo).expanduser()
    except RuntimeError as error:
        raise Refused(f"roles: {args.repo}: {error}") from None
    if not root.is_dir():
        raise Refused(f"roles: {args.repo} is not a folder")
    root = repository_root(root.resolve())
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", root.name).strip("-._") or "repo"
    digest = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:8]
    return {"id": f"{name}-{digest}-{args.id}"}


STATE_COMMANDS = {"start": command_start, "next": command_next, "done": command_done, "gate": command_gate,
                  "reopen": command_reopen, "relevel": command_relevel, "status": command_status,
                  "align": command_align, "reply": command_reply, "confidence": command_confidence,
                  "resume": command_resume, "drop": command_drop}


def main(argv: list[str] | None = None) -> int:
    if sys.stdout:  # None when it is closed
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")  # as config.py prints, in any locale
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--map", help="the map to read, instead of the settings or the shipped roles.json")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", parents=[shared], help="list every error in the map, or print ok")
    qualify = commands.add_parser("run-id", help="the id a repository's TODO item runs under")
    qualify.add_argument("id", metavar="ID")
    qualify.add_argument("--repo", required=True, metavar="DIR", help="the repository's root folder")
    profiled = argparse.ArgumentParser(add_help=False, parents=[shared])
    profiled.add_argument("--profile", metavar="NAME", help="the profile to apply to the map (default: none)")
    listing = commands.add_parser("list", parents=[profiled], help="print the stages and roles of one level or all")
    listing.add_argument("--level", type=int)
    listing.add_argument("--class", dest="risk", metavar="CLASS")
    listing.add_argument("--text-only", action="store_true", help="keep each stage's text_only roles")
    brief = commands.add_parser("brief", parents=[profiled], help="print one role's brief for an item")
    brief.add_argument("--sources", metavar="JSON", help="competition inputs as one JSON list of paths or URLs")
    brief.add_argument("--gen", type=int, help="competition generation from next")
    brief.add_argument("--candidate", type=int, help="planner number from next")
    brief.add_argument("role")
    brief.add_argument("--level", type=int, required=True)
    brief.add_argument("--item", required=True)
    brief.add_argument("--stage")
    brief.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    brief.add_argument("--text-only", action="store_true", help="refuse a role the stage leaves out for text-only")
    brief.add_argument("--dir", help="the item's folder, where its pipeline is, instead of one under state_dir")
    item = argparse.ArgumentParser(add_help=False, parents=[profiled])
    item.add_argument("item", metavar="ITEM")
    item.add_argument("--dir", help="the item's folder, instead of one under state_dir")
    start = commands.add_parser("start", parents=[item], help="start the item's pipeline at a level")
    start.add_argument("--candidates", type=int, help="run 2 or 3 independent planners at plan")
    start.add_argument("--level", type=int, required=True)
    start.add_argument("--text-only", action="store_true", help="the item changes only text, no code")
    commands.add_parser("next", parents=[item], help="print what the item does now")
    done = commands.add_parser("done", parents=[item], help="record that the stage next named has run")
    done.add_argument("--candidate", type=int, help="planner number for --kind schema --role plan")
    done.add_argument("--gen", type=int, help="competition generation from next, for --kind schema")
    done.add_argument("stage", metavar="STAGE")
    done.add_argument("--fail", action="store_true", help="the stage failed: on review build runs again, on "
                      "<x>-review <x> does; with --kind, any stage, as the failure class says")
    done.add_argument("--kind", metavar="K", help="the failure class, with --fail; none spends a round: schema: "
                      "run the role again, the second strike stops; limit: wait, then run again; the third stops; "
                      "auth: pause until resume; base-moved: back to plan, or build")
    done.add_argument("--role", metavar="R", help="with --kind schema: the role whose reply was not the JSON asked for")
    done.add_argument("--wait", type=int, metavar="S", help=f"with --kind limit: seconds to wait, 1 to {WAIT_MAX} "
                      f"(the retry-after; {LIMIT_WAIT} when left out)")
    done.add_argument("--note", help=f"one line of at most {NOTE_MAX} characters")
    done.add_argument("--n", type=int, metavar="N", help="the n next gave; refused when the item moved on since")
    gate = commands.add_parser("gate", parents=[item], help="record that the gate next named was passed")
    gate.add_argument("after", metavar="AFTER")
    gate.add_argument("--by", required=True, metavar="WHO")
    gate.add_argument("--who", metavar="WHO")
    reopen = commands.add_parser("reopen", parents=[item], help="take a done stage, and every stage after it, "
                                                               "out of done")
    reopen.add_argument("stage", metavar="STAGE")
    reopen.add_argument("--note", help=f"one line of at most {NOTE_MAX} characters")
    resume = commands.add_parser("resume", parents=[item], help="clear the stop next reports, to run its stage again")
    dropping = commands.add_parser("drop", parents=[item], help="close the item, on the user's word, without "
                                   "delivering it")
    dropping.add_argument("--note", required=True, help=f"the user's reason: one line of at most {NOTE_MAX} "
                          f"characters")
    resume.add_argument("--note", help=f"one line of at most {NOTE_MAX} characters")
    relevel = commands.add_parser("relevel", parents=[item], help="change the level, the kind, or the rounds left")
    relevel.add_argument("--level", type=int)
    kind = relevel.add_mutually_exclusive_group()
    kind.add_argument("--text-only", dest="kind", action="store_const", const="text")
    kind.add_argument("--code", dest="kind", action="store_const", const="code")
    relevel.add_argument("--more-rounds", type=int, metavar="N", help="give N more review rounds (1 to 5)")
    status = commands.add_parser("status", parents=[item], help="print the item's state and what it does now")
    status.add_argument("--read-only", action="store_true",
                        help="compute what status prints in memory: a stale alignment page is forgotten in the "
                             "output only, and nothing is locked or written")
    commands.add_parser("align", parents=[item], help="write the item's alignment page from JSON on stdin")
    answer = commands.add_parser("reply", parents=[item], help="check a role's reply on stdin for scope_check and "
                                                               "save it under stages/ or compete/")
    answer.add_argument("--gen", type=int, help="competition generation from next")
    answer.add_argument("--candidate", type=int, help="planner number from next")
    answer.add_argument("stage", metavar="STAGE")
    answer.add_argument("role", metavar="ROLE")
    answer.add_argument("--n", type=int, metavar="N", help="the n next gave; refused when the item moved on since")
    answer.add_argument("--check", action="store_true", help="check only, for an item with no pipeline: save nothing")
    answer.add_argument("--level", type=int, help="with --check: the level whose stage names the role")
    answer.add_argument("--text-only", action="store_true", help="with --check: the stage's text-only roles")
    check = commands.add_parser("confidence", parents=[item], help="check situate's answers and their quotes before "
                                                                   "the alignment gate or build")
    check.add_argument("--repo", required=True, metavar="PATH", help="the checkout situate read")
    check.add_argument("--clear", action="append", default=[], metavar="ID", help="an open answer the user settled")
    check.add_argument("--by", choices=["user"], help="who cleared it: only the user")
    check.add_argument("--note", help=f"one line of at most {NOTE_MAX} characters: the user's answer")
    profile = commands.add_parser("profile", help="list, show, pick, or try the profiles in the settings")
    verbs = profile.add_subparsers(dest="verb", required=True)
    verbs.add_parser("list", parents=[shared], help="print every profile's name and only_in")
    verbs.add_parser("show", parents=[shared], help="print a profile and the map with it applied").add_argument("name")
    verbs.add_parser("pick", parents=[shared], help="print the profile whose only_in holds a folder").add_argument(
        "--cwd", default=".", metavar="DIR", help="the folder to match (default: the current one)")
    verbs.add_parser("try", parents=[shared], help="check a candidate profile read on stdin, saving nothing"
                     ).add_argument("name", metavar="NAME")
    go = commands.add_parser("go", help="open, add, wait, resume, result, unpark, overlap, ask, answer, extend, "
                             "transcript, show, or close: the record of a go run")
    runs = go.add_subparsers(dest="verb", required=True)
    which = argparse.ArgumentParser(add_help=False)
    which.add_argument("--run", metavar="ID", help="the run's id, as go open printed it")
    opening = runs.add_parser("open", parents=[profiled], help="open a run of these items")
    opening.add_argument("items", nargs="+", metavar="ITEM")
    opening.add_argument("--max-minutes", type=int, metavar="N", help="the run's own limit of minutes worked, "
                         "instead of go_on.limits.max_minutes")
    opening.add_argument("--transcript", metavar="FILE", help="this session's transcript, when it is not found from "
                         "CLAUDE_CODE_SESSION_ID")
    runs.add_parser("transcript", parents=[which], help="record the managing session's transcript for the report's "
                    "audit").add_argument("--path", metavar="FILE", help="the transcript file (default: found from "
                                          "CLAUDE_CODE_SESSION_ID)")
    runs.add_parser("add", parents=[which], help="put an item in the open run").add_argument("item", metavar="ITEM")
    runs.add_parser("wait", parents=[which], help="the run waits on the user from now")
    runs.add_parser("resume", parents=[which], help="the wait on the user ends now")
    ending = runs.add_parser("result", parents=[which], help="record how an item of the run ended, or set it "
                             "aside with parked")
    ending.add_argument("item", metavar="ITEM")
    ending.add_argument("result", choices=(*RESULTS, "parked"))
    ending.add_argument("--reason", metavar="TEXT", help="with parked: why the item is set aside")
    runs.add_parser("unpark", parents=[which], help="put a parked item of the run back to work").add_argument(
        "item", metavar="ITEM")
    question = runs.add_parser("ask", parents=[which], help="keep a question the run asks the user about an item, or "
                               "about the run without ITEM")
    question.add_argument("item", nargs="?", metavar="ITEM")
    question.add_argument("--box", required=True, choices=BOXES, help="where the question came up")
    question.add_argument("--text", required=True, help="the question")
    longer = runs.add_parser("extend", parents=[which], help="go on past a limit: --minutes, --reset-breaker, or both")
    longer.add_argument("--minutes", type=int, metavar="N", help="N more minutes past the limit or the minutes "
                        "worked, the larger")
    longer.add_argument("--reset-breaker", action="store_true", help="set failures_in_row to 0")
    reply = runs.add_parser("answer", parents=[which], help="keep the user's answer to question N")
    reply.add_argument("n", type=int, metavar="N")
    reply.add_argument("--text", required=True, help="the answer")
    asking = runs.add_parser("overlap", parents=[which, shared], help="at build start: may ITEM build beside the "
                             "run's other builds; records the build when it may")
    asking.add_argument("item", metavar="ITEM")
    asking.add_argument("--dir", help="the item's folder, instead of one under state_dir")
    asking.add_argument("--request", metavar="PATH", help="the file whose ## Touches the item has, when it is not "
                        "stages/request.md in the item's folder")
    asking.add_argument("--cwd", default=".", metavar="DIR", help="the checkout whose git.worktree.use counts "
                        "(default: the current folder)")
    runs.add_parser("show", parents=[which], help="print every open run, or with --run that one: the minutes "
                    "worked and whether it must stop")
    runs.add_parser("close", parents=[which], help="end the run, keeping its record as go-<id>.json")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            data, path, profiles = read_map(args.map, every_profile=True)
            named = f", profiles {', '.join(sorted(profiles))}" if profiles else ""
            print(f"ok: {len(data['roles'])} roles, levels 1-5, map {path}{named}")
            return 0
        if args.command == "run-id":
            result = command_run_id(args)
        elif args.command in STATE_COMMANDS:
            result = STATE_COMMANDS[args.command](args)
        elif args.command == "profile":
            result = command_profile(args)
        elif args.command == "go":
            result = command_go(args)
        else:
            result = command_list(args) if args.command == "list" else command_brief(args)
    except Refused as refusal:
        print(refusal, file=sys.stderr)
        return 1
    except OSError as error:  # a folder or file the state commands cannot read or write
        print(f"roles: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    return 1 if args.command == "profile" and args.verb == "try" and not result["ok"] else 0


if __name__ == "__main__":
    sys.exit(main())
