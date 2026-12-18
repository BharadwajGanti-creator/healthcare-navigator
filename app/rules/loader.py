"""Fail-closed rule set loading."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from app.contracts.evidence import ApprovalStatus
from app.contracts.rule_artifacts import ApprovedRuleSet
from app.rules.storage import (
    ACTIVE_RULES_FILE,
    approved_path,
    load_artifact,
    rules_root,
    verify_approved_artifact,
)
from app.settings import RuntimeMode


class RuleLoadError(Exception):
    pass


def load_active_rule_set(
    data_dir: Path,
    *,
    assessment_date: date,
    allow_test_only: bool = False,
    runtime_mode: RuntimeMode = RuntimeMode.PRODUCTION,
) -> ApprovedRuleSet:
    path = rules_root(data_dir) / ACTIVE_RULES_FILE
    if not path.exists():
        raise RuleLoadError("no active approved rule set")
    bundle = ApprovedRuleSet.model_validate_json(path.read_text(encoding="utf-8"))
    if bundle.approval.status != ApprovalStatus.APPROVED:
        raise RuleLoadError("active rule set not approved")

    for artifact in bundle.artifacts:
        ap = approved_path(data_dir, artifact.artifact_id)
        if not ap.exists() or not verify_approved_artifact(ap):
            raise RuleLoadError(f"artifact integrity failed: {artifact.artifact_id}")
        loaded = load_artifact(ap)
        if loaded.approval.status != ApprovalStatus.APPROVED:
            raise RuleLoadError(f"artifact no longer approved: {artifact.artifact_id}")
        if loaded.test_only:
            if runtime_mode == RuntimeMode.PRODUCTION:
                raise RuleLoadError(
                    "test_only rules cannot be used in production runtime mode"
                )
            if not allow_test_only:
                raise RuleLoadError(
                    "test_only rules require non_production_test runtime and "
                    "HCNAV_ALLOW_TEST_FIXTURES=true"
                )
        if loaded.effective_from and assessment_date < loaded.effective_from:
            raise RuleLoadError("artifact not effective for assessment date")
        if loaded.effective_to and assessment_date > loaded.effective_to:
            raise RuleLoadError("artifact expired for assessment date")

    if bundle.effective_from and assessment_date < bundle.effective_from:
        raise RuleLoadError("bundle not effective for assessment date")
    return bundle
