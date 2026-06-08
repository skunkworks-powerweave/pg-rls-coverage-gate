# Forking this into your product

There is no domain code to strip — you supply your tenant-discriminator column,
your schema, and your allow-list. Wiring it in is three steps.

## 1. Copy the parametrizable live test and point it at your schema

Start from the bundled `tests/test_live_db.py` and edit the four caller-owned
constants at the top:

```python
# your_repo/tests/test_rls_coverage.py
DOCUMENTED_ALLOWLIST = {
    "tenant_registry",   # carries tenant_id but IS the tenant table — not isolated
    "shared_catalog",    # by-design cross-tenant lookup
    # "legacy_events",   # tracked residual: FORCE pending migration NNN
}
MUST_BE_FORCED = ["accounts", "events", "ledger"]   # regression guard (optional)
TENANT_COLUMN = "tenant_id"     # or "org_id" / "workspace_id"
SCHEMA = "public"
DSN_ENV_VARS = ("DATABASE_DIRECT_URL_SESSION", "DATABASE_URL")
```

Keep the allow-list in one place — it is the auditable list of "tables we have
*decided* don't need FORCE RLS, and why."

## 2. Run it where it makes sense

The live test is `@pytest.mark.live` and skips without a DSN, so it's inert in
ordinary CI. Run it deliberately:

```bash
DATABASE_URL=postgresql://… pytest -m live tests/test_rls_coverage.py
```

Good places to run it:

- **A nightly / pre-release job** against the real schema — catches drift from
  out-of-band changes.
- **After applying migrations** in an ephemeral DB — catches a new un-forced
  tenant table at PR time.

## 3. (Optional) Unit-test your *intended* coverage with no database

The pure `compute_rls_offenders` lets you assert your declared coverage without
ever connecting:

```python
from pg_rls_coverage_gate import compute_rls_offenders

DECLARED_TENANT_TABLES = {"accounts", "events", "ledger", "tenant_registry"}
DECLARED_FORCED        = {"accounts", "events", "ledger"}
ALLOWLIST              = {"tenant_registry"}

def test_intended_coverage_is_complete():
    assert compute_rls_offenders(DECLARED_TENANT_TABLES, DECLARED_FORCED, ALLOWLIST) == []
```

## Using your own connection management

You are not required to use `load_dsn` or `psycopg` — any DB-API cursor works:

```python
from pg_rls_coverage_gate import assert_no_undocumented_offenders

with my_pool.connection() as conn:          # asyncpg-sync wrapper, sqlalchemy, etc.
    assert_no_undocumented_offenders(conn.cursor(), DOCUMENTED_ALLOWLIST)
```

## What NOT to change

- The `relkind IN ('r','p')` predicate — dropping `'p'` reintroduces the
  partitioned-parent blind spot.
- The `NOT relispartition` filter — including children produces false-positive
  noise that gets the gate ignored.
- Treating the allow-list as *subtracted*, explicit data — never hard-code an
  exception into the query.
