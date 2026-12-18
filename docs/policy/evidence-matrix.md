# GP Visit Card — official evidence matrix (human review)

**Status:** FETCHED, NOT APPROVED  
**Live corpus release (ingested, pending approval):** `20261217T200818.701174Z-5b8ceda3`  
**Fetched at (UTC):** 2026-12-17T20:08:22Z via `python -m app.ingestion.cli --live-fetch`  
**Synthetic golden fixtures:** unchanged; separate under `tests/golden/scenarios_v1.yaml`.

This matrix maps **pathways** to **sources** and **engine fields**. Numeric thresholds are **not** asserted here—reviewers must extract them from cited sources into proposed rule artifacts.

## Pathways (engine tracks)

| Track ID | Applicable population (structural) | Primary sources | Rule artifact fields required | Applicant fields required | Effective-date evidence | Unresolved ambiguities |
|----------|-----------------------------------|-----------------|------------------------------|---------------------------|-------------------------|------------------------|
| `automatic_age_under_8` | Age &lt; 8, resident | `hse_gp_visit_cards_hub` | `automatic_tracks.age_under_8` | `age_years`, residency flags | **None parsed** (`effective_from: null` on all snapshots) | Confirm automatic GP Visit Card vs Medical Card messaging on hub |
| `automatic_age_70_or_over` | Age ≥ 70, resident | `hse_gp_visit_cards_hub` | `automatic_tracks.age_70_or_over` | `age_years`, residency | **None parsed** | Overlap with Medical Card route; discretionary cases in assessment PDF |
| `automatic_carer` | Carer benefit/allowance claim | `hse_gp_visit_cards_hub`, assessment PDF | `automatic_tracks.carers_benefit_or_allowance` | `receives_carers_benefit_or_allowance` | **None parsed** | Exact benefit types qualifying; evidence of receipt not collected in v1 API |
| `means_test_8_to_69` | Age 8–69, resident | `hse_gp_visit_card_8_to_69`, application form PDF, assessment PDF | `means_test_rates.*`, `boundary_semantics`, `evidence_chunk_id` per rate row | `marital_living`, `income`, optional `dependants`, `allowable_expenses[]` | **None parsed** | Published web rates vs PDF vs guidelines; expense categories vs `category` ids; third-level dependant rules |
| `out_of_scope` | Engine fallback for invalid ages | — | — | — | — | — |

## Source inventory (live fetch)

| source_id | URL | content_sha256 (release) | authority | approval | proposed_rule_candidates (automated flags) |
|-----------|-----|--------------------------|-----------|----------|----------------------------------------|
| `hse_gp_visit_cards_hub` | https://www2.hse.ie/services/schemes-allowances/gp-visit-cards/gp-visit-cards/ | `59be4a026ad25d6de250de82b106cf192b9b4dd0a003bd385355b9b0636f5fad` | primary | **pending** | (included in 134 total candidates — review `review_packet.md`) |
| `hse_gp_visit_card_8_to_69` | https://www2.hse.ie/services/schemes-allowances/gp-visit-cards/gp-visit-card-8-to-69/ | `a2e2afcc93539fefaf51d4869ddbbd607365808bc4eba3d350e269c5f5ebfe36` | primary | **pending** | |
| `hse_gp_visit_application_form_pdf` | https://assets.hse.ie/media/documents/Medical_Card_and_GP_Visit_Card_Application_Form.pdf | `fbb0dca1b9a337a72dcb7f06a7b0c149638d6798db9c90f494aed81d84cedbb3` | primary | **pending** | |
| `hse_national_assessment_guidelines_pdf` | https://www2.healthservice.hse.ie/files/690/ | `15662f5d7c7e3d765fa90c5c92da701a8b7425019cdbe79ad8d7f91d13b6b2be` | primary | **pending** | |

**134** `proposed_rule_candidates` were generated in `review_packet.json` (currency/threshold excerpts only — **not** approved rules).

## Structured rule fields (artifact schema v1)

Per `ApprovedRuleArtifact` / `MeansTestRatesV1`:

- `automatic_tracks` (booleans per pathway)
- `means_test_rates.basic_weekly_threshold_eur` keyed by `MaritalThresholdKey`
- `dependant_under_16_weekly_eur`, `dependant_16_plus_weekly_eur`
- `boundary_semantics` (comparison policy at threshold)
- `effective_from` / `effective_to` (must be reviewer-supplied when known)
- `source_id`, `source_content_sha256`, optional `evidence_chunk_id`
- `test_only: false` for production-bound artifacts
- `approval.status: pending` until human sign-off

## Human-review artifacts (on disk)

| Artifact | Path |
|----------|------|
| Review packet (markdown) | `data_live/corpus/releases/20261217T200818.701174Z-5b8ceda3/review_packet.md` |
| Review packet (JSON) | `data_live/corpus/releases/.../review_packet.json` |
| Proposed rule template (empty rates) | `docs/policy/proposed/gp_visit_card_PROPOSED_TEMPLATE.json` |

**Fetching ≠ approval.** Corpus and rules remain ineligible for production reasoning until explicit `hcnav-corpus` / `hcnav-rules` approve commands with real reviewer identity.