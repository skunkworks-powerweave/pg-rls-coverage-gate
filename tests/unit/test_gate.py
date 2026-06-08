"""Unit tests for the high-level gate helpers, using a fake cursor + load_dsn."""

import pytest

from pg_rls_coverage_gate import (
    CoverageResult,
    assert_core_tables_forced,
    assert_no_undocumented_offenders,
    check_rls_coverage,
    load_dsn,
)


class _Relation:
    """A pg_class-like relation row for the fake cursor (see test_introspection)."""

    def __init__(
        self,
        name,
        relkind="r",
        relispartition=False,
        relforcerowsecurity=False,
        columns=("tenant_id",),
        schema="public",
    ):
        self.name = name
        self.relkind = relkind
        self.relispartition = relispartition
        self.relforcerowsecurity = relforcerowsecurity
        self.columns = set(columns)
        self.schema = schema


class FakeCursor:
    """A stand-in DB-API cursor that interprets the two helper queries."""

    def __init__(self, relations):
        self._relations = list(relations)
        self._result = []

    def execute(self, sql, params):
        if "EXISTS" in sql:
            schema, _schema2, tenant_column = params
            self._result = [
                (r.name,)
                for r in self._relations
                if r.schema == schema
                and r.relkind in ("r", "p")
                and not r.relispartition
                and not r.relforcerowsecurity
                and tenant_column in r.columns
            ]
        else:
            schema, candidates = params
            wanted = set(candidates)
            self._result = [
                (r.name,)
                for r in self._relations
                if r.schema == schema
                and r.relkind == "r"
                and r.relforcerowsecurity
                and r.name in wanted
            ]

    def fetchall(self):
        return list(self._result)


def _schema():
    return [
        _Relation("accounts", relkind="r", relforcerowsecurity=True),
        _Relation("ledger", relkind="r", relforcerowsecurity=True),
        _Relation("events", relkind="r", relforcerowsecurity=False),       # offender
        _Relation("sys_registry", relkind="r", relforcerowsecurity=False), # allow-listed
    ]


def test_check_rls_coverage_subtracts_allowlist():
    res = check_rls_coverage(FakeCursor(_schema()), {"sys_registry"})
    assert isinstance(res, CoverageResult)
    assert res.offenders == ["events"]
    assert res.covered is False
    assert "events" in res.failure_message()


def test_check_rls_coverage_covered_when_offender_allowlisted():
    res = check_rls_coverage(FakeCursor(_schema()), {"events", "sys_registry"})
    assert res.offenders == []
    assert res.covered is True


def test_assert_no_undocumented_offenders_raises():
    with pytest.raises(AssertionError) as exc:
        assert_no_undocumented_offenders(FakeCursor(_schema()), {"sys_registry"})
    assert "events" in str(exc.value)


def test_assert_no_undocumented_offenders_passes_when_allowlisted():
    assert_no_undocumented_offenders(FakeCursor(_schema()), {"events", "sys_registry"})


def test_assert_core_tables_forced_passes():
    assert_core_tables_forced(FakeCursor(_schema()), ["accounts", "ledger"])


def test_assert_core_tables_forced_flags_missing():
    with pytest.raises(AssertionError) as exc:
        assert_core_tables_forced(FakeCursor(_schema()), ["accounts", "events"])
    assert "events" in str(exc.value)


def test_load_dsn_prefers_first_env_var(monkeypatch):
    monkeypatch.setenv("PRIMARY_DSN", "postgresql://primary")
    monkeypatch.setenv("FALLBACK_DSN", "postgresql://fallback")
    assert (
        load_dsn(env_vars=("PRIMARY_DSN", "FALLBACK_DSN")) == "postgresql://primary"
    )


def test_load_dsn_falls_back(monkeypatch):
    monkeypatch.delenv("PRIMARY_DSN", raising=False)
    monkeypatch.setenv("FALLBACK_DSN", "postgresql://fallback")
    assert (
        load_dsn(env_vars=("PRIMARY_DSN", "FALLBACK_DSN")) == "postgresql://fallback"
    )


def test_load_dsn_empty_when_unset(monkeypatch):
    monkeypatch.delenv("NOPE_A", raising=False)
    monkeypatch.delenv("NOPE_B", raising=False)
    assert load_dsn(env_vars=("NOPE_A", "NOPE_B")) == ""


def test_load_dsn_reads_env_file_without_overriding_real_env(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        '# a comment\nFILE_DSN="postgresql://from-file"\nOTHER=ignored\n'
    )
    monkeypatch.delenv("FILE_DSN", raising=False)
    assert (
        load_dsn(env_path=env_file, env_vars=("FILE_DSN",))
        == "postgresql://from-file"
    )
    # The real environment must win over the file (setdefault semantics).
    monkeypatch.setenv("FILE_DSN", "postgresql://from-real-env")
    assert (
        load_dsn(env_path=env_file, env_vars=("FILE_DSN",))
        == "postgresql://from-real-env"
    )
