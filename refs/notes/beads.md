# beads
https://github.com/gastownhall/beads @ 0c9c8e6 · Licence: MIT; beads-mcp, npm package, and BDP also MIT; Oracle A harness MIT OR Apache-2.0; notices list Dolt, Go MySQL Server, and Dolt driver as Apache-2.0.
Queue-oriented task and memory system with conditional claims and priming for handoffs.

## Taken
- Claim a task before working by using a conditional operation that assigns the task and changes its state together; if another agent already took it, return to the queue. `README.md:73-76` → `implement`
- When adding notes or merging metadata, start from the latest task version; the repository documents lost updates when the merge used an earlier read. `cmd/bd/update.go:519-546` → `implement`
- In handoff, distinguish an expired memory search from an empty collection, and if a cap cuts entries, say how many were omitted and how to recover them. `cmd/bd/prime.go:565-613,670-705` → `handoff`
- Reserve space for the memory-status warning even under a rigid cap; the repository counts it outside entry limits and admits a first entry above the cap. `cmd/bd/prime.go:708-737` → `handoff`

## Avoided
- Do not interpret a batch error as full rollback: `bd update` may update some IDs and exit with an error from the rest, so check each result before retrying. `cmd/bd/update.go:89-97`
