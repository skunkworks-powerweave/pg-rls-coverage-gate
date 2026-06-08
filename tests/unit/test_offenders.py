"""Unit tests for the pure offender computation (no database)."""

from pg_rls_coverage_gate import compute_rls_offenders


def test_returns_unforced_tenant_tables_minus_allowlist():
    tenant = {"accounts", "events", "ledger", "sys_registry"}
    forced = {"accounts", "ledger"}            # these two are FORCE'd
    allowlist = {"sys_registry"}               # by-design cross-tenant table
    # "events" is tenant-scoped, not forced, not allow-listed -> the lone offender.
    assert compute_rls_offenders(tenant, forced, allowlist) == ["events"]


def test_empty_when_all_forced():
    tenant = {"accounts", "events", "ledger"}
    forced = {"accounts", "events", "ledger"}
    assert compute_rls_offenders(tenant, forced) == []


def test_empty_when_unforced_are_all_allowlisted():
    # By-design cross-tenant catalog/registry tables: they carry the tenant
    # column but are not tenant-isolated, so they are documented exceptions.
    tenant = {"tenant_registry", "shared_catalog", "system_settings"}
    forced = set()
    allowlist = {"tenant_registry", "shared_catalog", "system_settings"}
    assert compute_rls_offenders(tenant, forced, allowlist) == []


def test_result_is_sorted_and_a_list():
    out = compute_rls_offenders({"zeta", "alpha", "mu"}, set(), set())
    assert out == ["alpha", "mu", "zeta"]
    assert isinstance(out, list)


def test_forced_tables_outside_tenant_set_are_ignored():
    # `forced` may contain tables that are not tenant-scoped; only the
    # intersection with the tenant set matters.
    tenant = {"events"}
    forced = {"some_global_lookup", "another_global"}
    assert compute_rls_offenders(tenant, forced) == ["events"]


def test_allowlist_entries_not_in_tenant_set_are_harmless():
    tenant = {"events"}
    allowlist = {"a_table_that_does_not_exist"}
    assert compute_rls_offenders(tenant, set(), allowlist) == ["events"]


def test_default_allowlist_is_empty():
    # Omitting the allow-list means every un-forced tenant table is an offender.
    assert compute_rls_offenders({"events", "accounts"}, set()) == ["accounts", "events"]


def test_accepts_arbitrary_iterables_not_just_sets():
    # Lists with duplicates, generators, tuples all work.
    tenant = ["a", "a", "b", "c"]
    forced = (x for x in ["b"])
    allowlist = iter(["c"])
    assert compute_rls_offenders(tenant, forced, allowlist) == ["a"]
