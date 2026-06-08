"""Parametrizable @live FORCE-RLS coverage gate against a real Postgres.

This is the live analogue of the pure tests: it connects to a real database
and asserts (a) no tenant-scoped top-level table lacks FORCE RLS outside the
documented allow-list, and (b) a caller-declared core set IS forced.

It is marked ``@pytest.mark.live`` and SKIPS unless a connection string is
configured, and ``pytest.importorskip("psycopg")`` skips it when the driver is
not installed. Nothing runs against a DB in ordinary CI — the coverage logic
itself is proven by ``tests/unit/test_offenders.py`` +
``tests/unit/test_introspection.py``.

DOMAIN-NEUTRAL: edit the three module constants below for YOUR schema. No table
names are hard-coded in the library — only in this caller-owned test file.
"""

import os
from pathlib import Path

import pytest

from pg_rls_coverage_gate import (
    assert_core_tables_forced,
    assert_no_undocumented_offenders,
    load_dsn,
)

pytestmark = pytest.mark.live

# --- Caller-supplied configuration (edit for your schema) -------------------

# Documented exceptions (NOT failures): each should be a tracked residual or a
# by-design cross-tenant system/catalog table (one that carries the tenant
# discriminator column but is not itself tenant-isolated — e.g. the tenant
# registry). Leave empty to require FORCE RLS on every tenant-scoped table.
DOCUMENTED_ALLOWLIST = set()

# A core sample that MUST be FORCE'd (positive assertion — catches a regression
# where a previously-forced table loses FORCE RLS). Leave empty to skip.
MUST_BE_FORCED = []

# Which column marks a table as tenant-scoped, and which schema to introspect.
TENANT_COLUMN = "tenant_id"
SCHEMA = "public"

# Environment variables to try, in order, for the connection string.
DSN_ENV_VARS = ("DATABASE_DIRECT_URL_SESSION", "DATABASE_URL")

# ---------------------------------------------------------------------------


def _dsn() -> str:
    # Optionally hydrate from a sibling .env, then read the env vars.
    here = Path(__file__).resolve()
    env_path = here.parent.parent / ".env"
    return load_dsn(env_path=env_path, env_vars=DSN_ENV_VARS)


@pytest.fixture
def cur():
    dsn = _dsn()
    if not dsn:
        pytest.skip("no live DSN configured")
    psycopg = pytest.importorskip("psycopg")
    conn = psycopg.connect(dsn, connect_timeout=20)
    try:
        yield conn.cursor()
    finally:
        conn.close()


def test_no_undocumented_tenant_table_lacks_force_rls(cur):
    assert_no_undocumented_offenders(
        cur, DOCUMENTED_ALLOWLIST, schema=SCHEMA, tenant_column=TENANT_COLUMN
    )


def test_core_tenant_tables_are_force_rls(cur):
    if not MUST_BE_FORCED:
        pytest.skip("no MUST_BE_FORCED core set declared")
    assert_core_tables_forced(cur, MUST_BE_FORCED, schema=SCHEMA)


def test_dsn_skip_path_is_clean():
    # A guard that documents the skip contract: with neither env var set and no
    # .env, load_dsn returns "" and the fixture skips (proven here without a DB).
    saved = {k: os.environ.pop(k, None) for k in DSN_ENV_VARS}
    try:
        assert load_dsn(env_path=Path("/nonexistent/.env"), env_vars=DSN_ENV_VARS) == ""
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
