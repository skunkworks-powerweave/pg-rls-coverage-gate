# pg-rls-coverage-gate

**A FORCE row-level-security coverage gate for multitenant Postgres — domain-neutral.**

In a multitenant Postgres schema, every tenant-scoped table needs RLS *forced*. Without `FORCE`, the table owner / service role *bypasses* RLS, and tenant isolation rests only on the application remembering to add `WHERE tenant_id = …` everywhere. One forgotten clause, or one table shipped with RLS enabled but not forced, is a cross-tenant leak. `pg-rls-coverage-gate` answers exactly one question and fails CI when the answer is wrong:

> *Which tenant-scoped top-level tables lack FORCE RLS, after subtracting the ones I have documented as exceptions?*

Three layers, smallest first:

1. **`compute_rls_offenders(tenant_tables, forced_tables, documented_allowlist)`** — the pure set difference. No database. Fully unit-testable.
2. **`tenant_tables_without_force(cursor, …)` / `forced_tables(cursor, …)`** — `pg_class` introspection over a DB-API cursor you supply. The driver is a seam — this package never imports one.
3. **`assert_no_undocumented_offenders` / `assert_core_tables_forced`** — drop-in assertions for a parametrizable pytest.

## The moat

The valuable, hard-to-fake part is the **correctness of the catalog query plus the residual discipline**. Two things sink naïve RLS gates:

- **Partitioned parents are a blind spot.** A partitioned table is `relkind = 'p'`, not the ordinary `'r'`. A gate that only checks `'r'` will happily let a *partitioned* tenant table ship without FORCE RLS. This gate checks `relkind IN ('r','p')` and **excludes partition children** (`relispartition`) because access to a child goes through the forced parent — so you get neither a false negative on the parent nor false-positive noise from the children.
- **"Allowed" must be explicit and subtracted, not hand-waved.** Some tables legitimately carry the tenant-discriminator column but are *not* tenant-isolated (a tenant registry, shared catalogs) or are tracked residuals. Those go in a **caller-supplied allow-list** that is subtracted from the offender set — so a NEW un-forced tenant table fails loudly while documented exceptions stay green and reviewable.

That combination — the right `pg_class` predicate (including `'p'`) *and* an explicit, subtractable allow-list — is what turns "we think isolation is fine" into a build that breaks the moment a leak-prone table is added. It is far cheaper to adopt as a 3-function primitive than to discover the gap in an incident review. See [docs/MOAT.md](docs/MOAT.md).

## Install

```bash
pip install -e .            # pure computation — zero runtime dependencies
pip install -e ".[postgres]"  # + psycopg, for live introspection
```

Pure standard library, Python 3.9+. `psycopg` is optional and only needed for the live gate.

## Quickstart

```python
from pg_rls_coverage_gate import compute_rls_offenders, assert_no_undocumented_offenders

# Pure — no DB. Which tenant tables aren't forced, minus the allow-list?
offenders = compute_rls_offenders(
    tenant_tables={"accounts", "events", "ledger", "tenant_registry"},
    forced_tables={"accounts", "ledger"},
    documented_allowlist={"tenant_registry"},   # by-design cross-tenant table
)
assert offenders == ["events"]                   # the lone leak-risk table

# Live — pass any DB-API cursor (e.g. psycopg). The driver is yours; this is the gate.
import psycopg                                    # doctest: +SKIP
with psycopg.connect("postgresql://…") as conn:   # doctest: +SKIP
    assert_no_undocumented_offenders(conn.cursor(), documented_allowlist={"tenant_registry"})
```

The bundled `tests/test_live_db.py` is a ready-to-edit parametrizable pytest: it's `@pytest.mark.live`, skips without a DSN, and `pytest.importorskip("psycopg")` skips it without the driver — so it's inert in ordinary CI while the pure logic is fully covered.

## What's here

- `compute_rls_offenders(...)` — the pure offender set difference
- `tenant_tables_without_force(cursor, *, schema=, tenant_column=)` — un-forced tenant tables (handles `'r'` and `'p'`, excludes children)
- `forced_tables(cursor, candidate_tables, *, schema=)` — which of a candidate set ARE forced
- `load_dsn(*, env_path=, env_vars=)` — resolve a connection string from env / `.env`
- `check_rls_coverage(...)` / `CoverageResult` — introspect-then-compute convenience
- `assert_no_undocumented_offenders(...)` / `assert_core_tables_forced(...)` — pytest-ready assertions

Full reference: [docs/API.md](docs/API.md). How to wire it into your schema: [docs/FORKING.md](docs/FORKING.md).

## License

MIT — see [LICENSE](LICENSE).

<!-- POWERWEAVE-SEO:START -->

---

## About Powerweave Skunkworks

**Powerweave Skunkworks** is the **AI R&D division** of [Powerweave Software Services](https://powerweave.com) — a rapid-innovation lab that turns real-world product feedback into working, reusable, open-source building blocks. Working in parallel to the main engineering backlog, a lean, cross-functional team of product and technology specialists (UX, data, software engineering, and AI) fast-tracks high-priority ideas into validated modules ready for full-scale build-out.

**`pg-rls-coverage-gate`** is one such building block — a **de-domained, MIT-licensed, dependency-light** component extracted from Powerweave's internal R&D and engineered to be forked into any SaaS or enterprise product.

- 🧪 **Powerweave Skunkworks on GitHub** — the organization hosting this repository
- 🌐 **Powerweave** — https://powerweave.com
- 💼 **Powerweave on LinkedIn** — https://www.linkedin.com/company/powerweave

## About Powerweave

[Powerweave Software Services Pvt. Ltd.](https://powerweave.com) is a digital-transformation company founded in 2001 and headquartered in Mumbai, India. With **25+ years of experience**, **1,700+ professionals**, and **350+ global customers**, Powerweave builds platforms, processes, and teams across **enterprise eCommerce, AI-powered procurement, Microsoft Dynamics ERP, business services, and sustainability** — with a strong focus on **cutting-edge AI automation** that streamlines workflows, reduces manual errors, and accelerates decision-making. Powerweave is **ISO 27001:2013** certified.

**Explore Powerweave**
- 🌐 Website — https://powerweave.com
- 💼 LinkedIn — https://www.linkedin.com/company/powerweave
- 𝕏 Twitter / X — https://twitter.com/powerweave
- ▶️ YouTube — https://www.youtube.com/channel/UCE1t_rg38z4n5BAg29PDZFA
- 📘 Facebook — https://www.facebook.com/PowerweaveSoftwareSolutions/
- 🛒 Enterprise eCommerce — https://www.powerweave.com/solutions/enterprise-ecommerce/
- 📦 AI-Powered Procurement — https://www.powerweave.com/solutions/procurement/
- 🧮 Microsoft Dynamics ERP — https://www.powerweave.com/solutions/microsoft-dynamics-erp/
- 🌱 Snowkap — Sustainability — https://www.snowkap.com/
- 🎨 Powerweave Studio — https://www.powerweavestudio.com/
- 🧑‍💼 About Us & Leadership — https://www.powerweave.com/about-us/
- 🚀 Careers — https://www.powerweave.com/careers/

## Maintainers — Powerweave Skunkworks

- [Rajesh Patel](https://www.linkedin.com/in/rajesh-patel-7ba1164/)
- [Tarun Bhasin](https://www.linkedin.com/in/tarun-bhasin/)
- [Ayadi Mishra](https://www.linkedin.com/in/ayadimishra-climate-adaptation-and-ecosystem-restoration/)
- [Rahil Naik](https://www.linkedin.com/in/rahil-naik-b32244349/)

---
<sub><b>Keywords:</b> postgres · rls · row-level-security · multitenant · isolation · ci-gate · governance · Powerweave · Powerweave Skunkworks · AI R&D · open source · MIT · Python · forkable.</sub>

<!-- POWERWEAVE-SEO:END -->
