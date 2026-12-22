---
kind: paper
id: CORE-OEM-API
title: CORE OEM API — F-40 Public Contract Declaration
status: canonical
doctrine_tier: foundational
---

# CORE OEM API — F-40 Public Contract Declaration

**Status:** Draft (F-40.1 output, 2026-06-02)
**Location:** `.specs/papers/CORE-OEM-API.md`
**Audience:** Internal (governance) + external (third-party OEM integrators)
**Authority:** Operational (this doc: the classification model and its criteria, not yet enforced by a rule) + Constitutional (rule `architecture.api.contract_current`: route membership)

Which routes are in the contract is decided by one artifact: the committed `docs/reference/openapi.json`, which the code renders (§3). This document says what each class means and how a route is classified; it does not list routes. When a route's classification contradicts the criteria in §3, the route is wrong and lands as a bug.

---

## 1. Purpose

ADR-085's 5+3 row for F-40 requires a **documented public contract** as a precondition to ship. ADR-084 D6 requires **interface symmetry**: every interface a commercial sidecar, plugin, or runtime fork uses must be a documented public interface available to any third party. Without a written line between "public contract" and "CORE-internal operator concern," neither of these is satisfiable.

This document is that written line. It classifies every endpoint under `src/api/` as one of:

- **`public`** — Part of F-40's stable surface. Consumers (CORE's own sidecars per ADR-084 D3, and third-party OEM integrators per the F-40 paper) may call. Stability semantics: ADR-087.
- **`internal`** — CORE operator / autonomy-loop concern. Reachable today over `127.0.0.1:8000` but no contract is offered; shape can change in any release. Not advertised to external consumers; the published OpenAPI document excludes these (`include_in_schema=False`).
- **`deprecated`** — Exists for backwards compatibility; scheduled for removal. Marked `deprecated: true` in the published document; see §5.1.

Routes labeled `public` collectively form **CORE OEM API v1**. The `/v1/` URL prefix is the wire signature of this contract.

## 2. Constitutional anchor

The classification is constrained by:

*Which routes are public is enforced by the rule `architecture.api.contract_current`. That a sidecar uses only those routes (ADR-084 D3, D6) is not yet enforced by a rule.*

- **ADR-084 D3** — Commercial sidecars MUST consume the open repo's state EXCLUSIVELY through F-40. Any state that a sidecar needs MUST be reachable via a `public` route.
- **ADR-084 D6** — No commercial-only API surface, ever. If a route is reachable by first-party commercial code, it MUST be `public`.
- **ADR-085 5+3 row** — F-40's exit criterion is "sidecar-shape commercial features F-20/F-34/F-45/F-47 can attach against it without private hooks." This restricts the work to sidecar attachability; full third-party OEM consumption (auth, rate limiting, public host binding) was **Phase B** scope (F-40.5/F-40.6), moved to core-platform by the CORE/core-platform split (ADR-116 Phase 2).

F-47 (managed Qdrant) is **dropped** from F-40 dependents during the F-40.1 recon. Recon found F-47 does not consume FastAPI at all — its "API" is the Qdrant wire protocol. The ADR-084 D8 sidecar bucket list still lists F-47 as a "degenerate sidecar (managed infrastructure with no commercial code at all)" — that bucket assignment remains correct; the F-40 dependency does not.

Effective F-40 consumers: **F-20**, **F-34**, **F-45 (read-side only)**. Three sidecars.


## 3. Classification

### 3.1 Where membership lives

A route is **`public`** exactly when the code publishes it in the OpenAPI document; it is **`internal`** when its route or router sets `include_in_schema=False`. `GET /v1/openapi.json` on a running daemon serves the document live, and `docs/reference/openapi.json` is its committed copy (ADR-087 D9). The committed copy is the list of public routes; nothing else is.

Rule `architecture.api.contract_current` requires the committed copy to equal what `api.openapi_document.render_openapi_document` renders from the audited tree. FastAPI publishes a route unless told otherwise, so without the rule a new route would join the contract silently. With it, the audit fails until the committed copy is regenerated (`core-admin docs generate --write`), and every change to the contract is a diff of that file in the pull request that makes it. That diff is where a classification is reviewed. The rule is blocking, mapped to its check (`cli_gate` / `openapi_current`). `tests/api/test_openapi_document.py` pins the same comparison and a sample of public and internal routes.

Until this document's 2026-12-21 revision, §3 listed routes by hand. The list had fallen 28 published operations behind the code (all of `/v1/secrets`, `/v1/lane`, `/v1/vectors` and `/v1/symbols`, three `/v1/project` routes, `/v1/thesis`, three `/v1/status` routes, and more), and its counts were wrong. The hand list is gone; the published document replaces it.

### 3.2 Criteria

A route is `public` when a consumer needs it to use CORE on the repository CORE governs, or a sidecar needs it to read CORE's state (ADR-084 D3). Examples: audit, census and coverage runs and their results; the proposal queue; atomic-action discovery and dispatch; read-only inspection (`/v1/status`, `/v1/decisions`, `/v1/refusals`, `/v1/analysis`, `/v1/components`, `/v1/search`); and the consumer operations on the governed repository reclassified by the ADR-146 amendment of 2026-10-03 (`/v1/lint`, `/v1/integrate`, `/v1/integrity/*`, `/v1/quality/imports`, `/v1/quality/tests`).

A route is `internal` when it is CORE's own operator, autonomy-loop or CI surface: daemon lifecycle (`/v1/daemon`), autonomous development and refactor dispatch, test-generation triggers, graph and vector synchronisation (`/v1/sync`), and CORE's own CI gate dispatch (the rest of `/v1/quality`). An OEM consumer that wants "run mypy on this code" does so in its own infrastructure rather than reach into CORE's gate dispatch.

Whether a route needs the governor is a separate axis: `ROUTER_EXPOSURE` and `require_governor` (ADR-132), enforced by the `architecture.api.*` exposure rules. A public route can be governor-gated (`/v1/integrity`, the mutating `/v1/secrets` routes).

### 3.3 Changing a classification

To make a route internal, set `include_in_schema=False` on it (or on its router) and regenerate the committed document. To make an internal route public, remove that flag and regenerate. Adding to the contract is additive; removing a public route follows ADR-087's deprecation lane (§5.1).

## 4. Sidecar attachment cross-check (F-40.1 recon, 2026-06-02)

A quick walk-through of each sidecar's needs against the `public` set:

- **F-20 (Convergence graph dashboard)** — needs `/v1/census/*` (5 public) + `/v1/status/db` + `/v1/status/drift` (both public). ✅ Fully served by the public contract.
- **F-34 (Web dashboard)** — needs F-20's set + `/v1/proposals/*` (6 public, including mutation surface for approve/execute/reject) + `/v1/audit/*` (4 public) + most of `/v1/inspect/*` (14 public). ✅ Fully served by the public contract.
- **F-45 (Hosted findings dashboard — read-side enrichment only)** — needs `/v1/audit/runs/{run_id}` (public) + parts of `/v1/inspect/analysis/*` (public). ✅ Fully served by the public contract.

No sidecar needs a route classified `internal`. **F-40 Phase A's "without private hooks" criterion was met by this classification.** F-40.4 (#553) formalised the walk-through and closed F-40 on 2026-06-02.

## 5. Machine-readable spec

The published OpenAPI spec for `/v1/` lives at `docs/reference/openapi.json` (committed; the authoritative contract per ADR-087 D9, amended 2026-10-03) and is also served at `/v1/openapi.json` by the running daemon. Both surfaces are generated from the same FastAPI route annotations in `src/api/v1/*_routes.py` — the committed snapshot is a point-in-time copy for consumers who want the contract without running CORE.

Per ADR-087 D9:
- `info.version` mirrors `core-runtime`'s PyPI version (or `0.0.0+source` in source-tree development mode).
- `info.x-stability-policy` links to ADR-087.
- Routes marked `internal` are absent from the spec (`include_in_schema=False`).

To regenerate the committed copy after a route annotation change:

```bash
core-admin docs generate --write
```

Rule `architecture.api.contract_current` and `tests/api/test_openapi_document.py` both fail when the committed copy differs from what the code renders.

### 5.1 Deprecation candidates

Per ADR-087 D4/D5: each route below carries `deprecated: true` in the spec and `Deprecation` / `Sunset` response headers, keeps working unchanged, and is removed no earlier than its sunset date and only at `/v2/`.

*These obligations are not yet enforced by a rule; tests check the markers and headers of the routes listed here.*

| Route | Deprecated | Sunset | Reason | Use instead |
|---|---|---|---|---|
| `POST /v1/project/docs` | 2026-10-03 | 2027-04-03 | Writes CORE's own `docs/10_CAPABILITY_REFERENCE.md` outside the proposal path; a second documentation generator beside ADR-167's. | `core-admin docs generate` |
| `GET /v1/analysis/clusters` | 2026-10-04 | 2027-04-04 | Never had a backend: the module it imported never existed, so it has always answered `available: false`. The response stays exactly that until removal. | — |
| `GET /v1/analysis/common-knowledge` | 2026-10-04 | 2027-04-04 | Never had a backend: the module it imported never existed, so it has always answered `available: false`. The response stays exactly that until removal. | `GET /v1/analysis/duplicates` |

## 6. What this contract does NOT promise

This classification declares route membership in the public contract. It does NOT yet promise:

- **Authentication / authorization** — CORE binds to localhost and runs auth-free; consumers do not identify themselves. Third-party OEM authentication was F-40.5, moved to core-platform (ADR-116 Phase 2).
- **Network reachability** — `127.0.0.1:8000` only. Host binding, rate limiting and publication were F-40.6, moved to core-platform as well.

Stability semantics (F-40.2) are ADR-087; the machine-readable surface (F-40.3, #552) is the published OpenAPI document of §5.

## 7. Updating this document

This is an operational document; it can change without an ADR amendment when:

- The criteria in §3.2 change in a way that does not change the classification model.
- A route is deprecated (add a row to §5.1; record the removal date per ADR-087's deprecation lane).

A route's classification is not changed here: it is changed in code and shows as a diff of `docs/reference/openapi.json` (§3.3).

An ADR amendment is required when:

- The classification model itself changes (e.g., adding a fourth class beyond public/internal/deprecated).
- Interface symmetry (ADR-084 D6) is challenged by a proposed first-party-commercial-only route.

## 8. References

- **Parent issue:** #414 (F-40 OEM API surface)
- **F-40.1 (this doc's source issue):** #550
- **F-40.3 (OpenAPI document):** #552, closed 2026-06-02
- **Constitutional anchors:** ADR-084 D3 + D6 + D8; ADR-085 §Context 5+3 row
- **Inventory recon:** session of 2026-06-02 (Task 2 of F-40 recon — endpoints walked, mixed routers classified per-route)
