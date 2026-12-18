from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.contracts.common import OutcomeClass
from app.contracts.reasoning import IncomeThresholdComparison
from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.domain.age_track import RuleTrack
from app.domain.gp_visit_card.engine import ReasoningReasonCode, assess_deterministic
from app.settings import RuntimeMode
from tests.corpus_helpers import approve_synthetic_rules, ingest_synthetic_release

_TEST_RUNTIME = RuntimeMode.NON_PRODUCTION_TEST


def _req(**kwargs) -> EligibilityRequest:
    base = dict(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=40,
        marital_living=MaritalLivingSituation.SINGLE_LIVING_ALONE,
        income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal("250.00")),
    )
    base.update(kwargs)
    return EligibilityRequest(**base)


def test_automatic_under_8(tmp_path):
    release = ingest_synthetic_release(tmp_path)
    approve_synthetic_rules(tmp_path, release)
    from app.rules.loader import load_active_rule_set

    rules = load_active_rule_set(
        tmp_path,
        assessment_date=date.today(),
        allow_test_only=True,
        runtime_mode=_TEST_RUNTIME,
    )
    assessment = assess_deterministic(
        _req(age_years=6, marital_living=None, income=None),
        rule_set=rules,
        evidence=None,
        assessment_date=date.today(),
    )
    assert assessment.outcome.outcome_class == OutcomeClass.LIKELY_ELIGIBLE
    assert assessment.outcome.rule_track == RuleTrack.AUTOMATIC_AGE_UNDER_8


def test_means_below_threshold(tmp_path):
    release = ingest_synthetic_release(tmp_path)
    approve_synthetic_rules(tmp_path, release)
    from app.rules.loader import load_active_rule_set

    rules = load_active_rule_set(
        tmp_path,
        assessment_date=date.today(),
        allow_test_only=True,
        runtime_mode=_TEST_RUNTIME,
    )
    assessment = assess_deterministic(
        _req(), rule_set=rules, evidence=None, assessment_date=date.today()
    )
    assert assessment.outcome.outcome_class == OutcomeClass.LIKELY_ELIGIBLE
    assert assessment.outcome.comparison == IncomeThresholdComparison.BELOW_THRESHOLD


def test_means_at_threshold_ineligible(tmp_path):
    release = ingest_synthetic_release(tmp_path)
    approve_synthetic_rules(tmp_path, release)
    from app.rules.loader import load_active_rule_set

    rules = load_active_rule_set(
        tmp_path,
        assessment_date=date.today(),
        allow_test_only=True,
        runtime_mode=_TEST_RUNTIME,
    )
    assessment = assess_deterministic(
        _req(income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal("300.00"))),
        rule_set=rules,
        evidence=None,
        assessment_date=date.today(),
    )
    assert assessment.outcome.outcome_class == OutcomeClass.LIKELY_INELIGIBLE


def test_missing_rules_fail_closed():
    assessment = assess_deterministic(
        _req(),
        rule_set=None,
        evidence=None,
        assessment_date=date.today(),
    )
    assert assessment.outcome.outcome_class == OutcomeClass.CANNOT_ASSESS
    assert ReasoningReasonCode.RULES_MISSING in assessment.reason_codes


def test_non_resident_cannot_assess(tmp_path):
    release = ingest_synthetic_release(tmp_path)
    approve_synthetic_rules(tmp_path, release)
    from app.rules.loader import load_active_rule_set

    rules = load_active_rule_set(
        tmp_path,
        assessment_date=date.today(),
        allow_test_only=True,
        runtime_mode=_TEST_RUNTIME,
    )
    assessment = assess_deterministic(
        _req(
            residency=ResidencyDeclaration(
                ordinarily_resident_in_ireland=False,
                intends_to_remain_at_least_one_year=True,
            )
        ),
        rule_set=rules,
        evidence=None,
        assessment_date=date.today(),
    )
    assert assessment.outcome.outcome_class == OutcomeClass.CANNOT_ASSESS
