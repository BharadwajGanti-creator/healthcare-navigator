# Rules engine capability gap analysis

Compared against GP Visit Card pathways in `docs/requirements.md` and HSE source classes. **Do not approximate** unsupported policy here.

| Policy / condition area | Engine / request support | Status |
|-------------------------|--------------------------|--------|
| Age &lt; 8 automatic | `derive_rule_track` + `automatic_tracks.age_under_8` | **Supported structurally** — rates/eligibility text not verified |
| Age ≥ 70 automatic | `automatic_tracks.age_70_or_over` | **Supported structurally** |
| Carer automatic | `automatic_tracks.carers_benefit_or_allowance` | **Partial** — boolean only; no benefit-type validation |
| Means test 8–69 | Threshold compare + dependant allowances + expense sum | **Partial** — see gaps below |
| Ordinary residency | `missing_fields` if false | **Supported** |
| Marital / household bands | `MaritalLivingSituation` → threshold key | **Partial** — four buckets only; no complex household compositions |
| Net weekly income | Single `net_weekly_income_after_tax_prsi_usc` | **Partial** — no PRSI/USC breakdown validation |
| Allowable expenses | Sum of `allowable_expenses` with category ids | **Partial** — categories not validated against ingested taxonomy |
| Dependant children | Under/16+ allowances | **Partial** — `in_full_time_third_level_not_grant_aided` on contract **not used** in engine allowance logic |
| Discretionary / exceptional cases | National assessment guidelines PDF | **Unsupported** — no discretionary node |
| Medical Card vs GP Visit Card choice | Multiple sources | **Unsupported** — single scheme endpoint |
| Cross-source rate reconciliation | Ingestion discrepancies list | **Detection only** — human must resolve before rule artifact |
| Effective dating | `effective_from` on artifacts/snapshots | **Unsupported automated** — snapshots returned `null` on live fetch |
| HSE online calculator parity | — | **Not implemented** |
| Citizens Information corroboration | Secondary tier in contracts | **Not wired** in live registry |

**Marking rule:** Production `likely_*` outcomes require human-approved non-`test_only` artifacts covering each active pathway row.