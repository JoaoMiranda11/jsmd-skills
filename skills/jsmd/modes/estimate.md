# estimate

Gives two dates for an item, ready for approval and in production, each as likely (p50) and safe (p85), measured
from the team's delivery history in working days. An estimate, never a promise. Run as
`/jsmd estimate <item or description> [start YYYY-MM-DD]`.

## Steps

1. Resolve the item's size and type.
   - From the tracker when the item has an id. From the user otherwise, in one line.
   - Without a size or type, estimate anyway: the script falls back to every row and says so.
2. Resolve the start: the date the user gives, else the first working day the item can start. With the item
   already in progress, use its start date and say so.
3. Run `scripts/estimate.py <start> --size <size> --type <type>`.
   - Without `estimate.history` in the settings, ask for a history file and pass `--history <file>`. Offer to add
     the source to the settings afterwards.
   - On `refused:`, relay the reason. With too little history, say how many rows are missing; give no number.
4. Show one table: target, p50 date, p85 date, then the criterion and `n` under it.
   - When the criterion is `all`, say the estimate ignores size and type, so it is rougher.
   - When a target is refused and the other is not, show the one that worked.
   - Name the gap between p50 and p85 in working days. A gap wider than p50 itself means the history is spread
     out: say so in one line, since the safe date then carries most of the risk.
5. Offer the sentence the user may reuse, one per target shown, each with its own `n`, built only from the output:
   "p85 of `n` similar items: ready by `<date>`." and "p85 of `n` similar items: in production by `<date>`." Say "past
   items" in place of "similar items" with criterion `all`. It goes into a message only through `comms`, and only as the
   user's own words (shared rule 10).

## Stop when

The table is shown with the script's dates, or the refusal and what would fix it.

## Pitfalls

- Never move a date by feel ("this one is simpler"). If the user knows the item differs, change the size or type
  given to the script and run it again.
- A history in which most items skipped the ready step (straight to done) measures something else: when `n` for
  `ready` is far below `n` for `deployed`, say so.
- An old estimate is not updated by shifting its dates. When the size, the type, or the start changes, run the
  script again.
- Dates are working days from the settings' calendar: a missing holiday moves every date. Check
  `routine.calendar` when a date lands on a day off.

Next: usually none. To tell someone the date, `comms`.
