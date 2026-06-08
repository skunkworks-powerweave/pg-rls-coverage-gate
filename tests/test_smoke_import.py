"""Smoke test: the package and every public symbol import cleanly."""


def test_package_imports():
    import pg_rls_coverage_gate  # noqa: F401

    assert pg_rls_coverage_gate.__version__


def test_public_symbols_present():
    import pg_rls_coverage_gate as g

    for name in (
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
    ):
        assert hasattr(g, name), f"missing public symbol: {name}"
        assert name in g.__all__, f"{name} not exported in __all__"
