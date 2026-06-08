# Architecture

`pg-rls-coverage-gate` is a three-module library. Only one module touches a
database, and it does so through a caller-supplied cursor — so the
decision-making core is pure and DB-free.

## Module map

| Module | Responsibility |
|--------|----------------|
| `pg_rls_coverage_gate/offenders.py` | `compute_rls_offenders(tenant_tables, forced_tables, documented_allowlist)` — the pure set difference `(tenant − forced) − allowlist`, returned sorted. No I/O, no domain, no driver. |
| `pg_rls_coverage_gate/introspection.py` | `tenant_tables_without_force(cursor, …)` + `forced_tables(cursor, …)` — the `pg_class` queries (run over a DB-API cursor you pass in) — and `load_dsn(…)` for resolving a connection string from env / `.env`. Imports no driver. |
| `pg_rls_coverage_gate/gate.py` | `check_rls_coverage(...)` (introspect → compute), `CoverageResult`, and the pytest-ready `assert_no_undocumented_offenders` / `assert_core_tables_forced`. |
| `pg_rls_coverage_gate/__init__.py` | Re-exports the public API and `__version__`. |

## Data flow

```
                ┌─ pure path (no DB) ──────────────────────────────┐
tenant_tables ──┤                                                  │
forced_tables ──┤──►  compute_rls_offenders(...)  ──► sorted[str]   │
allowlist ──────┘                                                  │
                └──────────────────────────────────────────────────┘

                ┌─ live path (your cursor) ────────────────────────┐
psycopg cursor ─►  tenant_tables_without_force(cursor)             │
                        │  (relkind IN ('r','p'),                  │
                        │   NOT relispartition,                    │
                        │   NOT relforcerowsecurity,               │
                        │   has tenant column)                     │
                        ▼                                          │
                   set[str] un-forced tenant tables                │
                        │                                          │
   documented_allowlist ┴──►  compute_rls_offenders(...)  ──► CoverageResult
                                                              │
                                       assert_*(...)  raises AssertionError
                                                              │ on any offender
                                                              ▼
```

## Seams (injection points)

| Seam | How to use it |
|------|----------------|
| **Database driver** | Not imported here. You connect (e.g. `psycopg.connect(dsn)`) and pass `conn.cursor()` to the introspection helpers. Any DB-API cursor works. |
| **Which tables are tenant-scoped** | The `tenant_column` parameter (default `"tenant_id"`) — set it to `"org_id"` / `"workspace_id"` / whatever marks tenancy in your schema. |
| **Schema** | The `schema` parameter (default `"public"`). |
| **Documented exceptions** | The `documented_allowlist` argument — your tracked residuals + by-design cross-tenant tables; subtracted from the offender set. |
| **Positive core set** | `assert_core_tables_forced(cursor, must_be_forced)` — a list of tables that MUST stay forced (regression guard). |
| **Connection string source** | `load_dsn(env_path=, env_vars=)` — choose which env vars and which `.env` to read. |
| Runtime dependencies | **None** for the pure path; `psycopg` (extra `postgres`) only for the live path. |

## Design invariants

- **The catalog query is the product.** The `relkind IN ('r','p')` + `NOT relispartition` + `NOT relforcerowsecurity` + tenant-column predicate is preserved exactly — partitioned parents are included, partition children are excluded.
- **Allow-list is subtracted, never embedded.** No table name is hard-coded in the library; documented exceptions are a caller-supplied set.
- **Pure core, injected I/O.** `compute_rls_offenders` is total and side-effect-free; the only I/O is the cursor you hand to the introspection helpers.
- **Deterministic output.** Offenders are returned sorted, so assertions and failure messages are stable.
