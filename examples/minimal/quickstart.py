"""Minimal, runnable example — no database required.

    python examples/minimal/quickstart.py

Demonstrates the pure offender computation (the heart of the gate) and the
high-level ``check_rls_coverage`` against a tiny fake cursor that mimics what
``psycopg`` would return. In production you would pass a real ``psycopg``
cursor instead of the fake one.
"""

from pg_rls_coverage_gate import (
    check_rls_coverage,
    compute_rls_offenders,
    load_dsn,
)

# 1) The pure computation: which tenant-scoped tables lack FORCE RLS, minus the
#    documented allow-list? No database involved.
tenant_tables = {"accounts", "events", "ledger", "tenant_registry"}
forced_tables = {"accounts", "ledger"}            # these two have FORCE RLS
allowlist = {"tenant_registry"}                   # by-design cross-tenant table

offenders = compute_rls_offenders(tenant_tables, forced_tables, allowlist)
print("offenders (un-forced tenant tables, minus allow-list):", offenders)
assert offenders == ["events"], offenders

# Add FORCE RLS to `events` and the gate goes green:
forced_tables.add("events")
print("after forcing 'events':", compute_rls_offenders(tenant_tables, forced_tables, allowlist))


# 2) The live shape, exercised with a fake cursor (same call you'd make with a
#    real psycopg cursor). A partitioned-parent ('p') table is included; its
#    partition children ('r' + relispartition) are excluded.
class _Rel:
    def __init__(self, name, relkind="r", child=False, forced=False):
        self.name, self.relkind, self.child, self.forced = name, relkind, child, forced


class FakeCursor:
    def __init__(self, rels):
        self._rels, self._out = rels, []

    def execute(self, sql, params):
        if "EXISTS" in sql:  # tenant_tables_without_force
            self._out = [
                (r.name,)
                for r in self._rels
                if r.relkind in ("r", "p") and not r.child and not r.forced
            ]
        else:  # forced_tables
            self._out = []

    def fetchall(self):
        return list(self._out)


schema = [
    _Rel("activity_log", relkind="p", forced=False),          # partitioned parent -> offender
    _Rel("activity_log_2026_01", relkind="r", child=True),    # partition child -> excluded
    _Rel("accounts", relkind="r", forced=True),               # forced -> not an offender
]
result = check_rls_coverage(FakeCursor(schema), documented_allowlist=set())
print("live-shape offenders:", result.offenders, "| covered:", result.covered)
assert result.offenders == ["activity_log"], result.offenders


# 3) Resolving a connection string is a one-liner (returns "" => skip, not fail).
dsn = load_dsn(env_vars=("DATABASE_URL",))
print("DSN configured:", bool(dsn))
