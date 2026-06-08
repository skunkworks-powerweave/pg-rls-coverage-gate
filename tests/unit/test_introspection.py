"""Unit tests for the live-introspection helpers, using a fake DB-API cursor.

No real Postgres is needed: ``FakeCursor`` models a pg_class catalog as a list
of relation rows and applies the SAME predicates the helper SQL applies
(``relkind IN ('r','p')`` / ``NOT relispartition`` / ``NOT relforcerowsecurity``
/ has the tenant column). This lets us prove the partitioned-parent ('p')
inclusion and partition-child exclusion behavior deterministically.
"""

from pg_rls_coverage_gate import forced_tables, tenant_tables_without_force


class _Relation:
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
    """A tiny stand-in that interprets the two helper queries over a catalog."""

    def __init__(self, relations):
        self._relations = list(relations)
        self._result = []

    def execute(self, sql, params):
        if "EXISTS" in sql:
            # tenant_tables_without_force: schema, schema, tenant_column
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
            # forced_tables: schema, candidate_list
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


def test_ordinary_unforced_tenant_table_is_an_offender():
    cur = FakeCursor([_Relation("events", relkind="r", relforcerowsecurity=False)])
    assert tenant_tables_without_force(cur) == {"events"}


def test_forced_table_is_not_an_offender():
    cur = FakeCursor([_Relation("accounts", relkind="r", relforcerowsecurity=True)])
    assert tenant_tables_without_force(cur) == set()


def test_table_without_tenant_column_is_ignored():
    cur = FakeCursor([_Relation("global_lookup", columns=("id", "label"))])
    assert tenant_tables_without_force(cur) == set()


def test_partitioned_parent_is_included():
    # relkind 'p' (PARTITIONED parent) must be caught — the historical blind spot.
    cur = FakeCursor(
        [_Relation("activity_log", relkind="p", relforcerowsecurity=False)]
    )
    assert tenant_tables_without_force(cur) == {"activity_log"}


def test_forced_partitioned_parent_is_not_an_offender():
    cur = FakeCursor(
        [_Relation("activity_log", relkind="p", relforcerowsecurity=True)]
    )
    assert tenant_tables_without_force(cur) == set()


def test_partition_children_are_excluded():
    # Children (relispartition=True) go through the FORCE'd parent; excluded.
    cur = FakeCursor(
        [
            _Relation("activity_log", relkind="p", relforcerowsecurity=True),
            _Relation(
                "activity_log_2026_01",
                relkind="r",
                relispartition=True,
                relforcerowsecurity=False,
            ),
            _Relation(
                "activity_log_2026_02",
                relkind="r",
                relispartition=True,
                relforcerowsecurity=False,
            ),
        ]
    )
    # Despite the children being un-forced, only the (forced) parent governs,
    # so there are no offenders.
    assert tenant_tables_without_force(cur) == set()


def test_parent_and_children_mixed_only_unforced_parent_surfaces():
    cur = FakeCursor(
        [
            _Relation("events", relkind="p", relforcerowsecurity=False),  # offender
            _Relation(
                "events_2026_01", relkind="r", relispartition=True
            ),  # child, excluded
            _Relation("accounts", relkind="r", relforcerowsecurity=True),  # forced
        ]
    )
    assert tenant_tables_without_force(cur) == {"events"}


def test_custom_tenant_column_and_schema():
    cur = FakeCursor(
        [
            _Relation("orgs", columns=("org_id",), schema="app"),
            _Relation("noise", columns=("tenant_id",), schema="public"),
        ]
    )
    assert tenant_tables_without_force(
        cur, schema="app", tenant_column="org_id"
    ) == {"orgs"}


def test_forced_tables_returns_intersection():
    cur = FakeCursor(
        [
            _Relation("accounts", relkind="r", relforcerowsecurity=True),
            _Relation("events", relkind="r", relforcerowsecurity=False),
            _Relation("ledger", relkind="r", relforcerowsecurity=True),
        ]
    )
    got = forced_tables(cur, ["accounts", "events", "ledger", "missing"])
    assert got == {"accounts", "ledger"}


def test_forced_tables_empty_candidates_short_circuits():
    cur = FakeCursor([_Relation("accounts", relforcerowsecurity=True)])
    assert forced_tables(cur, []) == set()
