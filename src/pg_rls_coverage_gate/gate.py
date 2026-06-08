"""High-level gate: run the live introspection, then the pure computation.

This is the convenience layer that ties :mod:`pg_rls_coverage_gate.introspection`
(which reads a live database via a caller-supplied cursor) to
:mod:`pg_rls_coverage_gate.offenders` (the pure set difference). Tests and
CI scripts can call :func:`check_rls_coverage` against a real cursor, or call
the pure ``compute_rls_offenders`` directly with synthetic inputs.

Nothing here is domain-specific: the tenant-table set comes from the live
schema, and the allow-list + the "must be forced" core set are caller-supplied.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List

from .introspection import (
    DEFAULT_SCHEMA,
    DEFAULT_TENANT_COLUMN,
    forced_tables,
    tenant_tables_without_force,
)
from .offenders import compute_rls_offenders


@dataclass(frozen=True)
class CoverageResult:
    """The outcome of a coverage check against a live schema."""

    offenders: List[str] = field(default_factory=list)
    """Tenant-scoped tables lacking FORCE RLS that are NOT on the allow-list."""

    @property
    def covered(self) -> bool:
        """``True`` iff there are no undocumented offenders."""
        return not self.offenders

    def failure_message(self) -> str:
        """Human-readable explanation for an assertion failure."""
        return (
            "tenant-scoped top-level tables lacking FORCE RLS (multitenant leak "
            "risk) that are NOT in the documented residual allow-list: "
            f"{self.offenders}"
        )


def check_rls_coverage(
    cursor,
    documented_allowlist: Iterable[str] = (),
    *,
    schema: str = DEFAULT_SCHEMA,
    tenant_column: str = DEFAULT_TENANT_COLUMN,
) -> CoverageResult:
    """Introspect ``cursor``'s schema and return the documented-minus offenders.

    Reads the set of tenant-scoped top-level tables that lack FORCE RLS via
    :func:`tenant_tables_without_force`, subtracts ``documented_allowlist``
    (your tracked residuals + by-design cross-tenant system tables) via the
    pure :func:`compute_rls_offenders`, and wraps the result.
    """
    unforced = tenant_tables_without_force(
        cursor, schema=schema, tenant_column=tenant_column
    )
    offenders = compute_rls_offenders(
        tenant_tables=unforced,
        forced_tables=(),  # `unforced` is already "tenant tables that are not forced"
        documented_allowlist=documented_allowlist,
    )
    return CoverageResult(offenders=offenders)


def assert_no_undocumented_offenders(
    cursor,
    documented_allowlist: Iterable[str] = (),
    *,
    schema: str = DEFAULT_SCHEMA,
    tenant_column: str = DEFAULT_TENANT_COLUMN,
) -> None:
    """Assert that no tenant-scoped table lacks FORCE RLS outside the allow-list.

    Raises ``AssertionError`` (with a descriptive message) on any undocumented
    offender. The positive-coverage analogue of the original gate's
    ``test_no_undocumented_tenant_table_lacks_force_rls``.
    """
    result = check_rls_coverage(
        cursor, documented_allowlist, schema=schema, tenant_column=tenant_column
    )
    assert result.covered, result.failure_message()


def assert_core_tables_forced(
    cursor,
    must_be_forced: Iterable[str],
    *,
    schema: str = DEFAULT_SCHEMA,
) -> None:
    """Assert that every table in ``must_be_forced`` IS FORCE-RLS'd.

    The positive assertion analogue of the original gate's
    ``test_core_tenant_tables_are_force_rls`` — catches a regression where a
    table that previously had FORCE RLS lost it. Raises ``AssertionError``
    naming the missing tables.
    """
    required = list(must_be_forced)
    forced = forced_tables(cursor, required, schema=schema)
    missing = sorted(set(required) - forced)
    assert not missing, (
        f"core tenant tables NOT FORCE-RLS'd (coverage regression?): {missing}"
    )
