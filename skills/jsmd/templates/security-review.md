# Security review checklist

<!-- Replaceable: an extension or mod can put its own security-review.md in overrides/, with its stack's files,
middlewares, and the issues behind each item. Keep the section letters and the "The diff touches" table. -->

Tags: `[API#]` OWASP API Security Top 10 (2023); `[PCI x]` PCI DSS v4.0 requirement. They are pointers, not an
audit.

| The diff touches | Sections |
|---|---|
| A route, handler, or callback | A, B, C, I |
| Authentication or authorization code: middleware, guards, sessions, roles, access policies | A, B, D |
| A field that arrives from a client, partner, or front end | B, D, F, N |
| A database query, shell command, file path or upload, server-side template, or deserializer | N |
| A client for another service or a new integration | C, D, F, G |
| Logs, analytics events, or data sent to third parties | F |
| Infra as code, pipelines, environment variables, secrets | E, G, K |
| A browser page, script, header, or iframe | D, H |
| Payments, amounts, discounts, payees, or anything that moves money | B, J |
| Feature flags or per-tenant configuration | L |
| Dependencies or the runtime version | K |
| An incident runbook, or a fix shipped during an incident | M, and the rows its files match |

## A. Route surface and authentication `[API2] [API5] [API9]`

- **A1.** Which authentication group does the new route join? A route outside every group needs a written reason.
- **A2.** A callback or webhook proves its origin (signature, shared secret, mTLS). Tenant, partner, or account
  taken from a header is not proof.
- **A3.** A route that adds its own credentials to the call it makes (an API key, a partner token) is never public.
- **A4.** An `OPTIONS` request gets only the CORS preflight answer, never the route's logic; `//`, `%2F`, and
  `..` in the path cannot reach another route than the one checked.
- **A5.** No API docs, debug routes, stack traces, or upstream error bodies in production responses.

## B. Authorization per resource and server-side rules `[API1] [API3] [API6]`

- **B1.** Every resource read or changed is checked against its owner (session, user, tenant), not only against
  "is logged in".
- **B2.** A value the server already knows (amount, payee, discount, document number, account) is taken from the
  server, or the request's copy is checked against it.
- **B3.** A gate enforced only in the front end (OTP, 3DS, consent, step order) is not a gate: the back end
  enforces it too.
- **B4.** Security state (fraud check, one-time use, verification done) is neither readable nor writable by the
  client, and the server never trusts the client's copy.
- **B5.** Responses carry only what the screen uses; personal data the client already sent is not echoed back.

## C. Input that becomes an outbound call `[API7] [API10]`

- **C1.** A URL from the client is never fetched by the server without a host allowlist, checked again on every
  redirect the client follows (SSRF can reach cloud metadata and credentials).
- **C2.** A user value placed in an outbound path is validated for format and escaped.
- **C3.** Responses from integrations are untrusted: check status, type, and size before using or relaying them.

## D. Tokens and identity `[API2]`

- **D1.** No access decision on a token whose signature, issuer, audience, and expiry were not verified. Parsing
  without verification only reads the expiry of a token you issued yourself.
- **D2.** Tokens and one-time codes stay out of URLs and query strings (proxy logs, history, Referer). The OAuth
  authorization code on a redirect is the exception when it is single-use, short-lived, and bound by PKCE.
- **D3.** A token never leaves a frame through `postMessage` with target `*`.
- **D4.** Where supported, a token is bound to the client (DPoP, mTLS) so a copied bearer token is useless.

## E. Secrets and configuration `[PCI 8] [PCI 3]`

- **E1.** No secret in code, committed env files, tests, notebooks, demo repos, chat, or public build variables
  (any prefix the bundler ships to the browser). A secret that reached git is rotated, not deleted.
- **E2.** New secrets come from the secret manager, wired through infra as code, not pasted into CI variables.
- **E3.** Required configuration is checked at boot and fails loudly; no silent fallback to an empty value.
- **E4.** Only secrets are marked as masked CI variables: a short masked value garbles every log it appears in.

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
  automation tokens cannot write to the repo.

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
  allowlists, and fraud checks.
- **I3.** Routes that list or look up data in bulk alert on volume per tenant, so abuse is found by you first.
- **I4.** CORS uses a per-environment allowlist built from real traffic: no `*` in origins or headers.

## J. Payments `[API6]`

- **J1.** A new payment path says how a retry avoids charging twice (idempotency key, lock, or state check).
- **J2.** Amount, discount, payee, and installments come from the server (see B2).
- **J3.** Missing optional data fails one feature, not every payment.

## K. Dependencies

- **K1.** New or updated libraries carry no known critical CVE; the runtime version is pinned.
- **K2.** The dependency and image scan actually runs in the pipeline; unused repos and services are archived.

## L. Flags and per-tenant configuration

- **L1.** Before switching a tenant's configuration, diff the merged old and new configuration.
- **L2.** A flag that changes a security behaviour has a tested rollback and a known time to take effect (caches,
  new versus open sessions).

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
