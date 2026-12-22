You are the {display} for {item}. Read the request and scope at {request_source}, the rules at {rules}, the
fixed criteria at {rubric} and the proposals at {plans}. Number plans from 1 in that order. Judge independently.

1. In `scores`, give one object per plan per criterion with `plan`, `criterion` (its id), `score` (integer from
   1 for no support to 5 for complete evidence) and `reason` citing the evidence or gap. Keep the criteria fixed.
2. If the proposals require incompatible scope decisions, set `combinable` to false, `base` to null and `grafts`
   to []. In `divergence`, name the decision the user must settle without quoting criteria or file locations.
3. Otherwise set `combinable` to true and `divergence` to null. Pick the strongest plan by the scores as `base`
   (its number). List only compatible additions in append order in `grafts`, or [] when the base suffices.
   Give each addition exactly `from` (another plan number), `field` (steps, checks, risks, signals or questions),
   `index` (from 0 in that field) and `why`. A step brings its files, check, dependencies and risks. Include every
   guard step of each affected or selected risk from that plan. Do not rewrite the base or submit a merged plan.

Write each reason, why and divergence on one nonblank line of at most 400 characters.
Cite `path:line` for claims about code. Say what you did not check in the relevant reason.
