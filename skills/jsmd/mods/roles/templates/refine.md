# The gates after `refine`

`team.md` step 3 runs this at every gate `next` names after `refine`, a resumed item's too. The `refine` stage itself
is recorded `done` as every stage is, with the `readiness` as its `--note`. Read the latest
`stages/<n>-refine-refine.json` and what `stages/notes.md` holds back for refine (`team.md` step 4). By the gate's
`who`: `refine`, steps 1 to 4; `user`, step 5.

1. When `plan` is done (an item started before the stage existed): `roles.py reopen <item> plan` first, so the plan
   runs again after this gate and takes refine's constraints; the gate stays where it is. When `build` is done too,
   ask the user first (within step 3's ask when it follows), saying the reopen takes the build out of done; append
   the answer to `stages/decisions.md`, and skip the reopen on a no, or when that file already holds a no to it.
2. With `readiness` `ready` and nothing held back that `stages/decisions.md` does not settle: write
   `stages/constraints.md` whole, each constraint's `what` and `evidence` and nothing else (empty when there are
   none), then `roles.py gate <item> refine --by refine`.
3. Else ask the user once, numbered, each entry with your recommendation: the readiness and why in one line, then
   each of refine's `needs`, then each situate `unknown` and scope question held back that `stages/decisions.md`
   does not settle and no need already names; when step 5's gate follows, its question too. When `build` is done,
   say that each reopen below takes the build out of done, so it runs again. Under `orchestrate
   auto` this is the refine box. Append each answer, in the user's words, to `stages/decisions.md`, then, by what
   it says:
   - a criterion changes: `roles.py reopen <item> scope`; a fact is wrong or missing, or the user says to look
     again: `reopen <item> situate`, or `reopen <item> scope` when `status` does not list `situate` as done (situate
     then runs before it). Either runs refine again;
   - a missing prerequisite is now in place, or new evidence leaves the facts and criteria as they are:
     `reopen <item> refine`;
   - go on as it is (decisions given, a blocker accepted, a not-fit overruled): write `stages/constraints.md` as
     step 2 says, then `gate <item> refine --by refine` when its verdict is `pass`, else `--by user --who refine`;
   - wait for a prerequisite: the item stays at the gate; in a go run, `go result <item> parked --reason <what it
     waits for> --run <id>`, and once it is in place, `reopen <item> refine` and `go unpark <item> --run <id>`;
   - drop it: `roles.py drop <item> --note <their reason>`, and in a go run `go result <item> dropped --run <id>`.
     Never drop an item without the user's word, whatever the readiness.
4. A reply that is not `ready` after a reopen goes to the user as step 3 says; never reopen refine on your own.
5. The gate with `who` `user` (level 5's, unless the profile's `stops` took it out): the user's yes to the criteria in
   step 3's ask passes it (`gate <item> refine --by user --who user`); else show the criteria of the scope reply and
   refine's reply, with step 3's warning when `build` is done, and pass it only on their yes to the criteria. A no
   or a change goes as step 3's bullets say, the answer in `stages/decisions.md` first.
6. At `confidence` (`team.md` step 3), for each id the check holds now whose answer the user gave at this stop, in
   `stages/decisions.md`: `--clear <id> --by user --note <the answer>`, without asking it again.
