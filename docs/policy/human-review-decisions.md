# Decisions required before live (non-synthetic) activation

| # | Decision | Owner | Blocks |
|---|----------|-------|--------|
| D1 | Approve corpus release `20261217T200818.701174Z-5b8ceda3` (or newer) via `hcnav-corpus approve` with real reviewer ID | HSE policy reviewer | Retrieval + gates |
| D2 | Reject or reconcile discrepancies between hub, 8–69 page, form PDF, and assessment PDF | Policy reviewer | Rule artifact accuracy |
| D3 | Set `effective_from` (and optional `effective_to`) per approved source snapshot | Policy reviewer | Assessment-date gates |
| D4 | Populate `gp_visit_card_PROPOSED_TEMPLATE.json` → submit pending → approve with production review flag | Policy + engineering | Production rule load |
| D5 | Map allowable expense `category` ids to form taxonomy | Policy reviewer | Expense deductions |
| D6 | Confirm carer automatic qualification benefit list | Policy reviewer | Carer track |
| D7 | Accept engine limitations (discretionary routes) or defer product scope | Product owner | Public assessments |
| D8 | Sign off live golden scenarios in `tests/golden_live/` (when authored) | Independent reviewer | Non-synthetic eval |
| D9 | Explicit go/no-go for any public endpoint | Product owner | Deployment |

**Automated systems must not** fabricate approver IDs, auto-approve fetch success, or activate `test_only: false` artifacts without CLI confirmation flags.