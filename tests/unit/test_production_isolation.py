from datetime import date

import pytest
from app.rules.loader import RuleLoadError, load_active_rule_set
from app.settings import RuntimeMode
from tests.corpus_helpers import approve_synthetic_rules, ingest_synthetic_release


def test_production_runtime_blocks_test_only_even_if_allow_flag_true(tmp_path):
    release = ingest_synthetic_release(tmp_path)
    approve_synthetic_rules(tmp_path, release)
    with pytest.raises(RuleLoadError, match="production runtime"):
        load_active_rule_set(
            tmp_path,
            assessment_date=date.today(),
            allow_test_only=True,
            runtime_mode=RuntimeMode.PRODUCTION,
        )