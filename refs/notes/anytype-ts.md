# anytype-ts
https://github.com/anyproto/anytype-ts @ be98dc4 · Licence: Any Source Available License 1.0 (idea only); third-party notices: React/React DOM/Tween.js/Dracula theme MIT, PDF.js worker Apache-2.0, tiny-lru BSD-3-Clause, hyphenation patterns LGPL without version; fonts: Roboto Mono Apache-2.0, Inter and IBM Plex Mono OFL-1.1, Graphik LCG Commercial Type EULA, Riccione-Xlight no license field found.
Anytype client repository; used only for subscription and scope ideas.

## Taken
Idea only: no code or text from this repository is used.
- Determine which source governs ordering before reconciling a local edit with a service response: manual lists preserve client-chosen position while ordered lists use middleware-calculated position. `src/ts/lib/util/subscription.ts:4-47` → `memory`
- Declare the queried space and the filters that can explain missing objects: ordinary search excludes hidden, deleted, and archived objects unless the caller explicitly asks across spaces. `src/ts/lib/util/subscription.ts:144-192,245-300` → `memory`

## Avoided
- Do not mark a subscription as active before creation is confirmed: the hash enters the map before the middleware call, and an error response can leave the entry behind, causing an identical retry to be rejected as duplicate. `src/ts/lib/util/subscription.ts:88-94,277-303`
