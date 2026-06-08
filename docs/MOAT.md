# The moat: a correct RLS coverage gate that survives partitioning

## The problem

Row-level security is the standard way to enforce tenant isolation in a shared
Postgres database. But RLS has a quiet, dangerous default: a policy that is
*enabled* but not *forced* does **not** apply to the table owner or a
`BYPASSRLS` / superuser role. Most application connections run as exactly such a
role. So "we enabled RLS" can be true while isolation is, in practice, only as
good as every `WHERE tenant_id = …` clause the application remembers to write.
A single missed clause — or a single table shipped with RLS enabled but not
`FORCE`d — is a cross-tenant data leak that no test will catch unless something
is specifically watching the catalog.

## The structural advantage

This library makes "every tenant-scoped table is FORCE'd" a **mechanically
checkable invariant** that breaks the build the moment it's violated — and it
gets two details right that naïve gates get wrong:

- **Partitioned parents are included.** A partitioned table is `relkind = 'p'`,
  not the ordinary `'r'`. A gate that scans only `'r'` relations will silently
  pass a *partitioned* tenant table that lacks FORCE RLS — and large
  tenant-scoped tables (event logs, activity feeds) are exactly the ones you
  partition. The query here uses `relkind IN ('r','p')`.
- **Partition children are excluded.** Access to a child goes through the
  forced parent, so child-level RLS is defense-in-depth only. Including children
  would flood the offender list with false positives and train people to ignore
  it. The query excludes `relispartition` relations.
- **Exceptions are explicit and subtracted.** Some tables carry the tenant
  column but are genuinely cross-tenant (a tenant registry; shared catalogs) or
  are tracked residuals. Those live in a caller-supplied allow-list that is
  *subtracted* — so documented exceptions stay green and reviewable, while a
  brand-new un-forced tenant table is an immediate, named failure.

## Why it is hard to retrofit

The expensive failure mode is discovering, during an incident review, that a
table has been leaking across tenants for months because nothing watched the
catalog. By then the question is not "fix the gate" but "audit every row that
was ever readable." Adopting the gate as a primitive means the invariant is
enforced from the first migration: a tenant table cannot be merged without
FORCE RLS unless someone explicitly adds it to the allow-list — a visible,
reviewable act. The cost is a three-function, mostly-pure library.

## Where it pays off most

Any shared-database multitenant system: SaaS control planes, B2B platforms,
internal multi-team data stores. It pairs naturally with a migration-linting
step (catch the missing `FORCE` at PR time) and a periodic `@live` run against
the production schema (catch drift from out-of-band changes). The pure
`compute_rls_offenders` also lets you unit-test your *intended* coverage —
asserting that your declared tenant-table list minus your allow-list is empty —
without a database at all.
