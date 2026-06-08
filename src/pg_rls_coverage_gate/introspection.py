"""Live Postgres introspection — the only database-touching module.

Two query helpers and a DSN loader. The query helpers take a DB-API cursor
(e.g. from ``psycopg``) so this module never imports a driver itself — the
driver is a *seam*: you connect however you like and pass the cursor in. That
keeps the pure offender computation in :mod:`pg_rls_coverage_gate.offenders`
fully testable without a database.

The critical correctness detail lives in the ``relkind`` filter:

* ``relkind = 'r'`` — ordinary tables.
* ``relkind = 'p'`` — PARTITIONED parents. These are easy to miss because a
  partitioned parent is not an ordinary ``'r'`` relation, yet it is the table
  access actually goes through. Omitting ``'p'`` is a real blind spot — a
  partitioned tenant table could ship without FORCE RLS and slip past a gate
  that only checked ``'r'``.
* ``NOT relispartition`` — exclude partition *children*. Access to a child
  goes through the FORCE'd parent, so child-level RLS is defense-in-depth
  only; including children would produce noisy false offenders.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, List, Optional, Set

# Discriminator-column-presence subquery is parameterized so callers supply
# their own tenant column name (e.g. "tenant_id", "org_id", "workspace_id").
DEFAULT_TENANT_COLUMN = "tenant_id"

# Schema introspected by default; override per call for non-public schemas.
DEFAULT_SCHEMA = "public"


def tenant_tables_without_force(
    cursor,
    *,
    schema: str = DEFAULT_SCHEMA,
    tenant_column: str = DEFAULT_TENANT_COLUMN,
) -> Set[str]:
    """Return the set of top-level tenant-scoped tables that lack FORCE RLS.

    A table qualifies when it is an ordinary (``'r'``) or partitioned-parent
    (``'p'``) relation in ``schema``, is NOT a partition child, does NOT have
    ``relforcerowsecurity`` set, and has a ``tenant_column`` column.

    ``cursor`` is any DB-API cursor (e.g. ``psycopg``); this module does not
    import a driver. ``schema`` and ``tenant_column`` are caller-supplied so no
    table or column name is hard-coded.
    """
    cursor.execute(
        """
        SELECT c.relname
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relkind IN ('r', 'p')  -- ordinary + PARTITIONED parents ('p' is a common blind spot)
          AND NOT c.relispartition                 -- exclude partition children (access goes through the parent)
          AND NOT c.relforcerowsecurity            -- not FORCE'd
          AND EXISTS (
              SELECT 1 FROM information_schema.columns col
              WHERE col.table_schema = %s AND col.table_name = c.relname
                AND col.column_name = %s
          )
        """,
        (schema, schema, tenant_column),
    )
    return {r[0] for r in cursor.fetchall()}


def forced_tables(
    cursor,
    candidate_tables: Iterable[str],
    *,
    schema: str = DEFAULT_SCHEMA,
) -> Set[str]:
    """Return the subset of ``candidate_tables`` that ARE FORCE-RLS'd.

    Used for the positive assertion: "this core set of tables MUST be forced."
    Restricts to ordinary (``'r'``) relations in ``schema`` with
    ``relforcerowsecurity`` set and a name in ``candidate_tables``.
    """
    candidates = list(candidate_tables)
    if not candidates:
        return set()
    cursor.execute(
        "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname=%s AND c.relkind='r' AND c.relforcerowsecurity AND relname = ANY(%s)",
        (schema, candidates),
    )
    return {r[0] for r in cursor.fetchall()}


def load_dsn(
    *,
    env_path: Optional[Path] = None,
    env_vars: Iterable[str] = ("DATABASE_DIRECT_URL_SESSION", "DATABASE_URL"),
) -> str:
    """Resolve a connection string from the environment (and an optional .env).

    If ``env_path`` is given and exists, its ``KEY=VALUE`` lines are loaded into
    ``os.environ`` with ``setdefault`` (so the real environment always wins;
    quotes and ``#`` comments are handled). Then the first non-empty value
    among ``env_vars`` is returned; an empty string means "no DSN configured",
    which the caller should treat as a skip rather than a failure.

    No driver import here — connecting is the caller's job (the live test does
    ``pytest.importorskip("psycopg")`` first).
    """
    if env_path is not None and env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    for var in env_vars:
        value = os.environ.get(var)
        if value:
            return value
    return ""
