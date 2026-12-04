# Security review checklist

<!-- Replaceable: an extension or mod can put its own security-review.md in overrides/, with its stack's files,
middlewares, and the issues behind each item. Keep the section letters and the "The diff touches" table. -->

Tags: `[API#]` OWASP API Security Top 10 (2023); `[PCI x]` PCI DSS v4.0 requirement. They are pointers, not an
audit.

| The diff touches | Sections |
|---|---|
| A route, handler, or callback | A, B, C, I |
| Authentication or authorization code: middleware, guards, sessions, roles, access policies | A, B, D |
| Role, permission, or account management; a new kind of account (service, federated, partner) | A, B, D |
| A field that arrives from a client, partner, or front end | B, D, F, N |
| A database query, shell command, file path or upload, server-side template, or deserializer | N |
| A client for another service or a new integration | C, D, F, G |
| Logs, analytics events, or data sent to third parties | F |
| Infra as code, pipelines, environment variables, secrets | E, G, K |
| A bypass list, mock switch, test hook, or a branch on the environment's name | E, L |
| A browser page, script, header, or iframe | D, H |
| Payments, amounts, discounts, payees, or anything that moves money | B, J |
| Feature flags or per-tenant configuration | L |
| Dependencies or the runtime version | K |
| An incident runbook, or a fix shipped during an incident | M, and the rows its files match |
| A schema migration, background job, queue consumer, retry, or circuit breaker | O |

## A. Route surface and authentication `[API2] [API5] [API9]`

- **A1.** Which authentication group does the new route join? A route outside every group needs a written reason.
- **A2.** A callback or webhook proves its origin (signature, shared secret, mTLS). Tenant, partner, or account
  taken from a header is not proof.
- **A3.** A route that adds its own credentials to the call it makes (an API key, a partner token) is never public.
- **A4.** An `OPTIONS` request gets only the CORS preflight answer, never the route's logic; `//`, `%2F`, and
  `..` in the path cannot reach another route than the one checked.
- **A5.** No API docs, debug routes, stack traces, or upstream error bodies in production responses.
- **A6.** A new kind of account (service, federated, partner) is decided on every path that handles accounts:
  lists, edits, sign-in, route groups. Paths nobody decided deny it.
- **A7.** A state-changing request authenticated by a cookie has a CSRF defence: `SameSite`, plus a token or an
  `Origin` check.
- **A8.** A redirect target taken from the request is a same-host relative path or comes from a fixed list.

## B. Authorization per resource and server-side rules `[API1] [API3] [API6]`

- **B1.** Every resource read or changed is checked against its owner (session, user, tenant), not only against
  "is logged in". That includes every id nested in a batch or list body.
- **B2.** A value the server already knows (amount, payee, discount, document number, account) is taken from the
  server, or the request's copy is checked against it.
- **B3.** A gate enforced only in the front end (OTP, 3DS, consent, step order) is not a gate: the back end
  enforces it too.
- **B4.** Security state (fraud check, one-time use, verification done) is neither readable nor writable by the
  client, and the server never trusts the client's copy. A verification result is bound to the client that
  passed it, used once, and expires soon.
- **B5.** Responses carry only what the screen uses; personal data the client already sent is not echoed back.
- **B6.** Nobody grants a role above their own, or edits or resets the credentials of an account at or above their
  level; the test covers every pair of actor and target role.
- **B7.** A closed, removed, or archived record refuses writes on every path, jobs and event consumers included.
  The guard is on by default; a path that skips it says why.
- **B8.** An empty, null, or missing scope (no tags, no tenants, an empty id list) grants nothing, never everything.
- **B9.** When a gate checks a structured field, the free text published beside it cannot carry the claim the gate
  refused.

## C. Input that becomes an outbound call `[API7] [API10]`

- **C1.** A URL from the client is never fetched by the server without a host allowlist, checked again on every
  redirect the client follows (SSRF can reach cloud metadata and credentials).
- **C2.** A user value placed in an outbound path is validated for format and escaped.
- **C3.** Responses from integrations are untrusted: check status, type, and size before using or relaying them.

## D. Tokens and identity `[API2]`

- **D1.** No access decision on a token whose signature, issuer, audience, expiry, and type (an access token, not
  a service or refresh token signed by the same key) were not verified. Parsing without verification only reads
  the expiry of a token you issued yourself.
- **D2.** Tokens and one-time codes stay out of URLs and query strings (proxy logs, history, Referer). The OAuth
  authorization code on a redirect is the exception when it is single-use, short-lived, and bound by PKCE.
- **D3.** A token never leaves a frame through `postMessage` with target `*`.
- **D4.** Where supported, a token is bound to the client (DPoP, mTLS) so a copied bearer token is useless.
- **D5.** Session tokens, one-time codes, and API keys are stored as hashes, in caches and rate-limit keys too.
- **D6.** Sign-out, removal, and a credential change revoke sessions on the server.

## E. Secrets and configuration `[PCI 8] [PCI 3]`

- **E1.** No secret in code, committed env files, tests, notebooks, demo repos, chat, or public build variables
  (any prefix the bundler ships to the browser). A secret that reached git is rotated, not deleted.
- **E2.** New secrets come from the secret manager, wired through infra as code, not pasted into CI variables.
- **E3.** Required configuration is checked at boot and fails loudly; no silent fallback to an empty value, a
  no-op, or a stub when the real dependency fails to start.
- **E4.** Only secrets are marked as masked CI variables: a short masked value garbles every log it appears in.
- **E5.** A bypass list, mock switch, or test hook is a privilege: no value the client sends turns it on, and when
  the setting that gates it is missing, the production-safe branch runs.
- **E6.** A secret created at run time (a new API key) is shown once to whoever asked for it, and never written to
  a report, artifact, or log.

## F. Personal data and logs `[PCI 3] [PCI 10]`

- **F1.** A new sensitive field (token, card, document number, phone, e-mail, code, cookie) is added to the log
  masking in the same change.
- **F2.** Whole requests or responses of integrations are not logged, nor the token of a failed authentication.
- **F3.** Personal data stays out of URLs, analytics events, and payloads to third parties.
- **F4.** Logs are enough for forensics (who, when, tenant, route, real client IP) and kept long enough to
  investigate an attack found days later.

## G. Infra, network, and pipeline `[API8]`

- **G1.** Databases, caches, queues, and dashboards require authentication and TLS, even on an internal network.
- **G2.** Each service's role reads only its own secrets and keys.
- **G3.** Internal calls use `https`.
- **G4.** The origin refuses traffic that skips the CDN or WAF in front of it.
- **G5.** Production deploys are manual and gated, apply the reviewed plan, never run from any branch's push;
  automation tokens cannot write to the repo, approve, or merge pull requests.
- **G6.** A pipeline value picked as `cond && a || b` falls to `b` whenever `a` is empty or unset, so a missing
  per-environment secret becomes another environment's. Scope the secret to its environment, or fail on empty.
- **G7.** Third-party actions and reusable workflows are pinned to a full commit sha, not a branch or a movable tag.
- **G8.** Each workflow declares the least permissions its jobs need.
- **G9.** No step counts on a run that an event made by the pipeline's own token would start (its push, tag, or
  PR starts no other workflow, except `workflow_dispatch` and `repository_dispatch`); the step dispatches the
  follow-up workflow itself.

## H. Browser pages `[PCI 6.4.3] [PCI 11.6.1]`

- **H1.** CSP is enforced, adds no `unsafe-inline` or `unsafe-eval`, and lists no development hosts in production.
- **H2.** `frame-ancestors` covers nested frames (the Referer shows only the parent).
- **H3.** HTML injection APIs (`innerHTML` and the like) only take static or escaped content.
- **H4.** Every `message` listener checks `event.origin` against an allowlist.
- **H5.** HSTS, `nosniff`, Referrer-Policy, and Permissions-Policy are set; a change to a payment page's headers
  or scripts, as the browser receives them, raises an alert.
- **H6.** A new third-party script is inventoried with its reason and allowed by exact host; on a payment page its
  integrity is pinned too (a subresource integrity hash, or a copy served by you).

## I. Abuse, limits, and client IP `[API4] [API6] [API8]`

- **I1.** The rate-limit key is not a value the attacker can mint at will (a fresh code, session, or id per call).
- **I2.** The client IP is the entry of `X-Forwarded-For` at position N from the right, N being the number of
  trusted proxies that append to it; never one further left, which the client can write. It feeds rate limits,
  allowlists, fraud checks, and the audit trail, and one helper derives it for all of them.
- **I3.** Routes that list or look up data in bulk alert on volume per tenant, so abuse is found by you first.
- **I4.** CORS uses a per-environment allowlist built from real traffic: no `*` in origins or headers.
- **I5.** A rate limiter keys on a stable client identity (never the source port), counts per route or bucket,
  sets a count and its expiry in one atomic step, reports when it fails open, and takes limits from real traffic.
- **I6.** An unauthenticated call cannot revoke, rotate, or lock another account's credential, and a lockout
  counter cannot be used to lock the owner out.

## J. Payments `[API6]`

- **J1.** A new payment path says how a retry avoids charging twice (idempotency key, lock, or state check).
- **J2.** Amount, discount, payee, and installments come from the server (see B2).
- **J3.** Missing optional data fails one feature, not every payment.

## K. Dependencies

- **K1.** New or updated libraries carry no known critical CVE; the runtime version is pinned. The scan covers the
  whole lockfile: a library that parses user files is flagged even when the diff did not touch it.
- **K2.** The dependency and image scan actually runs in the pipeline; unused repos and services are archived.
- **K3.** The runtime and framework lines in use still get security fixes: check their end-of-life dates, and
  report one already past it or a few months from it, with the date.

## L. Flags and per-tenant configuration

- **L1.** Before switching a tenant's configuration, diff the merged old and new configuration.
- **L2.** A flag that changes a security behaviour has a tested rollback and a known time to take effect (caches,
  new versus open sessions).
- **L3.** A check behind a flag or environment value is judged at its deployed value: off in production, it does
  not exist there.

## M. During an incident

- **M1.** Export aggregates and masked samples the same day, before log retention deletes them.
- **M2.** Rotate every credential the affected component could read, not only the one seen in use.

## N. Input that reaches a query, command, file, or parser `[PCI 6.2.4]`

- **N1.** Queries take user values only as bound parameters; a column, table, or sort key from the client comes
  from a fixed list.
- **N2.** No shell runs a string built from user input; arguments go as a list to the program itself.
- **N3.** A path built from user input is resolved and checked to stay inside its base folder; an upload is
  limited in size and type, stored under a name the server picks, and never served from where it executes.
- **N4.** Untrusted bytes are parsed only into plain data (JSON, safe YAML loader), never into language objects.
- **N5.** User text reaches a server-side template only as data, never as part of the template itself.
- **N6.** A parser of user files is tested under production constraints (read-only filesystem, memory limit).

## O. Schema changes, jobs, and consumers `[API4]`

- **O1.** A schema change sets a lock timeout and tolerates state a real environment may already have (the column
  exists, the index is there); one that adds a constraint adds it unvalidated and validates it in a later step.
- **O2.** A new foreign key: every delete of the referenced table is found and handled, and a failed write logs
  its cause.
- **O3.** Every retry ends: an error that will not go away reaches a terminal state, not a retry loop.
- **O4.** With several instances running, a poller, consumer, or scheduled job claims work atomically (a lease,
  `SKIP LOCKED`), bounds the work in flight, and checks and writes in one transaction.
- **O5.** A consumer checks current state and writes in one atomic step (a conditional update, a version check, or a
  lock), so a late or replayed event cannot bring back what was removed.
- **O6.** One tenant's client errors (4xx) do not trip a breaker or limit that every tenant shares.
