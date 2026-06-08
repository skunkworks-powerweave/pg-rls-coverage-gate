"""pg-rls-coverage-gate — a FORCE row-level-security coverage gate for Postgres.

In a multitenant Postgres schema, every tenant-scoped table needs RLS *forced*
— without FORCE, the table owner / service role bypasses RLS and isolation
rests only on application ``WHERE`` clauses. This library answers one question:
"which tenant-scoped top-level tables lack FORCE RLS, after subtracting the
ones I have documented as exceptions?"

Public API:

    from pg_rls_coverage_gate import (
        compute_rls_offenders,                       # pure, no DB
        tenant_tables_without_force, forced_tables,  # live pg_class introspection
        load_dsn,
        check_rls_coverage, CoverageResult,
        assert_no_undocumented_offenders, assert_core_tables_forced,
        DEFAULT_TENANT_COLUMN, DEFAULT_SCHEMA,
    )

Domain-neutral: the tenant-table set comes from your live schema, and the
allow-list, the "must be forced" core set, the tenant-discriminator column, and
the schema are all caller-supplied — no table names are hard-coded. The pure
``compute_rls_offenders`` needs no database; the live introspection takes a
DB-API cursor so the driver stays a seam. See ``docs/API.md`` and
``examples/minimal``.
"""
from __future__ import annotations

from .gate import (
    CoverageResult,
    assert_core_tables_forced,
    assert_no_undocumented_offenders,
    check_rls_coverage,
)
from .introspection import (
    DEFAULT_SCHEMA,
    DEFAULT_TENANT_COLUMN,
    forced_tables,
    load_dsn,
    tenant_tables_without_force,
)
from .offenders import compute_rls_offenders

__all__ = [
    "compute_rls_offenders",
    "tenant_tables_without_force",
    "forced_tables",
    "load_dsn",
    "check_rls_coverage",
    "CoverageResult",
    "assert_no_undocumented_offenders",
    "assert_core_tables_forced",
    "DEFAULT_TENANT_COLUMN",
    "DEFAULT_SCHEMA",
]

__version__ = "1.0.0"
