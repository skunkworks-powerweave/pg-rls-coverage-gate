# API reference

```python
from pg_rls_coverage_gate import (
    compute_rls_offenders,
    tenant_tables_without_force, forced_tables, load_dsn,
    check_rls_coverage, CoverageResult,
    assert_no_undocumented_offenders, assert_core_tables_forced,
    DEFAULT_TENANT_COLUMN, DEFAULT_SCHEMA,
)
```

## `compute_rls_offenders(tenant_tables, forced_tables, documented_allowlist=()) -> list[str]`

The pure core — no database. Returns the sorted list of tables that are in
`tenant_tables` (you consider them tenant-scoped) but NOT in `forced_tables`
(they lack FORCE RLS) and NOT in `documented_allowlist` (tracked residuals /
by-design cross-tenant tables): `sorted((tenant − forced) − allowlist)`.

All three arguments are any iterables of strings; duplicates are fine. An empty
list means full coverage. `forced_tables` may contain non-tenant tables — only
the intersection with `tenant_tables` matters.

## `tenant_tables_without_force(cursor, *, schema="public", tenant_column="tenant_id") -> set[str]`

Live introspection. Runs a `pg_class` query over the supplied DB-API `cursor`
and returns the set of **top-level** tenant-scoped tables lacking FORCE RLS:

- `relkind IN ('r', 'p')` — ordinary tables **and partitioned parents**.
- `NOT relispartition` — partition **children excluded** (access goes through
  the forced parent).
- `NOT relforcerowsecurity` — not FORCE'd.
- has a `tenant_column` column.

`cursor` is any DB-API cursor (this module imports no driver). `schema` and
`tenant_column` are parameterized — no name is hard-coded.

## `forced_tables(cursor, candidate_tables, *, schema="public") -> set[str]`

Returns the subset of `candidate_tables` that ARE FORCE-RLS'd (ordinary `'r'`
relations in `schema` with `relforcerowsecurity` set). Returns `set()` when
`candidate_tables` is empty (no query issued).

## `load_dsn(*, env_path=None, env_vars=("DATABASE_DIRECT_URL_SESSION", "DATABASE_URL")) -> str`

Resolves a connection string. If `env_path` exists, its `KEY=VALUE` lines are
loaded with `setdefault` (the real environment wins; `#` comments and quotes
handled), then the first non-empty value among `env_vars` is returned. An empty
string means "not configured" — callers should skip, not fail. Imports no
driver.

## `check_rls_coverage(cursor, documented_allowlist=(), *, schema="public", tenant_column="tenant_id") -> CoverageResult`

Convenience: calls `tenant_tables_without_force(...)`, subtracts
`documented_allowlist` via `compute_rls_offenders`, and wraps the result.

## `CoverageResult`

Frozen dataclass.

| Member | Description |
|--------|-------------|
| `offenders: list[str]` | sorted tenant-scoped tables lacking FORCE RLS, minus the allow-list |
| `covered: bool` *(property)* | `True` iff `offenders` is empty |
| `failure_message() -> str` | human-readable explanation for an assertion failure |

## `assert_no_undocumented_offenders(cursor, documented_allowlist=(), *, schema="public", tenant_column="tenant_id") -> None`

Raises `AssertionError` (with `CoverageResult.failure_message()`) if any
tenant-scoped table lacks FORCE RLS outside `documented_allowlist`. The live
analogue of "no undocumented tenant table lacks FORCE RLS."

## `assert_core_tables_forced(cursor, must_be_forced, *, schema="public") -> None`

Raises `AssertionError` naming any table in `must_be_forced` that is NOT
FORCE-RLS'd — a regression guard catching a table that lost FORCE RLS.

## Constants

`DEFAULT_TENANT_COLUMN == "tenant_id"`, `DEFAULT_SCHEMA == "public"`.
