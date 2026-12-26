In `review` at level 3 or higher, when the diff touches a game, add the questions it reaches to
`## 2` step 4. Trace each answer through the changed path and its callers.

- **Frame budget.** At the target frame rate, how much time remains on the critical path? At peak entity count,
  can repeated work or a wait for another thread push a frame over that limit?
- **Allocations per frame.** What does the loop allocate per update, per entity and per frame? Where is it
  released or reused? Can cleanup stall a later frame?
- **Save compatibility.** Can a copy of the oldest supported save load, save again and reload with progress
  intact? What happens to the original on an interrupted upgrade or an unknown version?
- **Network authority.** Who owns each state change? Where does that peer validate the sender and the action?
  Can a duplicate, late or reordered input apply a change twice or overwrite newer state?
- **Asset references.** After a rename, move or removal, do references by path and by id still resolve in the
  packaged build? Are assets loaded only at runtime included there?

Mark an answer without evidence as unverified. Name the missing capture, fixture or check.
