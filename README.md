# pg-rls-coverage-gate

**A FORCE row-level-security coverage gate for multitenant Postgres — domain-neutral.**

In a multitenant Postgres schema, every tenant-scoped table needs RLS *forced*. Without `FORCE`, the table owner / service role *bypasses* RLS, and tenant isolation rests only on the application remembering to add `WHERE tenant_id = …` everywhere. One forgotten clause, or one table shipped with RLS enabled but not forced, is a cross-tenant leak. `pg-rls-coverage-gate` answers exactly one question and fails CI when the answer is wrong:

> *Which tenant-scoped top-level tables lack FORCE RLS, after subtracting the ones I have documented as exceptions?*

Three layers, smallest first:

1. **`compute_rls_offenders(tenant_tables, forced_tables, documented_allowlist)`** — the pure set difference. No database. Fully unit-testable.
2. **`tenant_tables_without_force(cursor, …)` / `forced_tables(cursor, …)`** — `pg_class` introspection over a DB-API cursor you supply. The driver is a seam — this package never imports one.
3. **`assert_no_undocumented_offenders` / `assert_core_tables_forced`** — drop-in assertions for a parametrizable pytest.

## The moat

The valuable, hard-to-fake part is the **correctness of the catalog query plus the residual discipline**. Two things sink naïve RLS gates:

- **Partitioned parents are a blind spot.** A partitioned table is `relkind = 'p'`, not the ordinary `'r'`. A gate that only checks `'r'` will happily let a *partitioned* tenant table ship without FORCE RLS. This gate checks `relkind IN ('r','p')` and **excludes partition children** (`relispartition`) because access to a child goes through the forced parent — so you get neither a false negative on the parent nor false-positive noise from the children.
- **"Allowed" must be explicit and subtracted, not hand-waved.** Some tables legitimately carry the tenant-discriminator column but are *not* tenant-isolated (a tenant registry, shared catalogs) or are tracked residuals. Those go in a **caller-supplied allow-list** that is subtracted from the offender set — so a NEW un-forced tenant table fails loudly while documented exceptions stay green and reviewable.

That combination — the right `pg_class` predicate (including `'p'`) *and* an explicit, subtractable allow-list — is what turns "we think isolation is fine" into a build that breaks the moment a leak-prone table is added. It is far cheaper to adopt as a 3-function primitive than to discover the gap in an incident review. See [docs/MOAT.md](docs/MOAT.md).

## Install

```bash
pip install -e .            # pure computation — zero runtime dependencies
pip install -e ".[postgres]"  # + psycopg, for live introspection
```

Pure standard library, Python 3.9+. `psycopg` is optional and only needed for the live gate.

## Quickstart

```python
from pg_rls_coverage_gate import compute_rls_offenders, assert_no_undocumented_offenders

# Pure — no DB. Which tenant tables aren't forced, minus the allow-list?
offenders = compute_rls_offenders(
    tenant_tables={"accounts", "events", "ledger", "tenant_registry"},
    forced_tables={"accounts", "ledger"},
    documented_allowlist={"tenant_registry"},   # by-design cross-tenant table
)
assert offenders == ["events"]                   # the lone leak-risk table

# Live — pass any DB-API cursor (e.g. psycopg). The driver is yours; this is the gate.
import psycopg                                    # doctest: +SKIP
with psycopg.connect("postgresql://…") as conn:   # doctest: +SKIP
    assert_no_undocumented_offenders(conn.cursor(), documented_allowlist={"tenant_registry"})
```

The bundled `tests/test_live_db.py` is a ready-to-edit parametrizable pytest: it's `@pytest.mark.live`, skips without a DSN, and `pytest.importorskip("psycopg")` skips it without the driver — so it's inert in ordinary CI while the pure logic is fully covered.

## What's here

- `compute_rls_offenders(...)` — the pure offender set difference
- `tenant_tables_without_force(cursor, *, schema=, tenant_column=)` — un-forced tenant tables (handles `'r'` and `'p'`, excludes children)
- `forced_tables(cursor, candidate_tables, *, schema=)` — which of a candidate set ARE forced
- `load_dsn(*, env_path=, env_vars=)` — resolve a connection string from env / `.env`
- `check_rls_coverage(...)` / `CoverageResult` — introspect-then-compute convenience
- `assert_no_undocumented_offenders(...)` / `assert_core_tables_forced(...)` — pytest-ready assertions

Full reference: [docs/API.md](docs/API.md). How to wire it into your schema: [docs/FORKING.md](docs/FORKING.md).

## License

MIT — see [LICENSE](LICENSE).
