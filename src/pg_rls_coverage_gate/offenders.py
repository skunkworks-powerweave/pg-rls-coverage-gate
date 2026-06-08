"""Pure offender computation — no database, no domain.

The heart of the gate is a tiny set difference: of the tables you consider
tenant-scoped, which ones lack FORCE row-level security, after subtracting the
ones you have explicitly documented as exceptions?

Multitenant isolation requires that every tenant-scoped top-level table (one
with a tenant-discriminator column) has RLS *forced* — without FORCE, the
owner/service role bypasses RLS and isolation rests only on application
``WHERE <tenant column>`` clauses. A table that is tenant-scoped but not FORCE'd
is an "offender": a multitenant-leak risk. A NEW such table that is not on the
documented allow-list is exactly what this computation surfaces.

This function is pure and fully unit-testable without a database: you hand it
three sets (which tables are tenant-scoped, which are forced, which are
documented exceptions) and it returns the sorted set of un-forced tenant tables
minus the allow-list.
"""
from __future__ import annotations

from typing import Iterable, List, Set


def compute_rls_offenders(
    tenant_tables: Iterable[str],
    forced_tables: Iterable[str],
    documented_allowlist: Iterable[str] = (),
) -> List[str]:
    """Return the sorted list of tenant-scoped tables lacking FORCE RLS.

    A table is an *offender* when it is in ``tenant_tables`` (you consider it
    tenant-scoped) but NOT in ``forced_tables`` (it does not have FORCE RLS),
    and it is NOT in ``documented_allowlist`` (a tracked residual or a
    by-design cross-tenant system/catalog table).

    ``tenant_tables`` / ``forced_tables`` / ``documented_allowlist`` are all
    caller-supplied — no table names are hard-coded here, which keeps the
    computation domain-neutral. ``forced_tables`` may freely contain tables
    that are not tenant-scoped; only the intersection with ``tenant_tables``
    matters.

    Returns a sorted ``list`` (deterministic, friendly for assertions and
    failure messages). Empty list means full coverage.
    """
    tenant = set(tenant_tables)
    forced = set(forced_tables)
    allowed = set(documented_allowlist)
    offenders: Set[str] = (tenant - forced) - allowed
    return sorted(offenders)
