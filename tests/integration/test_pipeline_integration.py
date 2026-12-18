from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.domain.gp_visit_card.engine import assess_deterministic
from app.retrieval.service import retrieve_lexical
from app.rules.loader import load_active_rule_set
from app.settings import RuntimeMode
from tests.corpus_helpers import (
    approve_and_index_synthetic,
    approve_synthetic_rules,
    ingest_synthetic_release,
)


def test_corpus_retrieval_rules_engine(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    approve_synthetic_rules(tmp_path, release_id)
    evidence = retrieve_lexical(tmp_path, query="means test income", corpus_release_id=release_id)
    rules = load_active_rule_set(
        tmp_path,
        assessment_date=date.today(),
        allow_test_only=True,
        runtime_mode=RuntimeMode.NON_PRODUCTION_TEST,
    )
    request = EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=35,
        marital_living=MaritalLivingSituation.SINGLE_LIVING_ALONE,
        income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal("250")),
    )
    assessment = assess_deterministic(
        request, rule_set=rules, evidence=evidence, assessment_date=date.today()
    )
    assert assessment.outcome.outcome_class.value.startswith("likely_")
    assert evidence.chunks
