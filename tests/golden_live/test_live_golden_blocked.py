"""Ensure live-policy golden suite is not executed by default."""

from pathlib import Path

import yaml


def test_live_golden_scenarios_blocked():
    path = Path(__file__).parent / "scenarios_live_v0.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["status"] == "blocked"
    assert data["scenarios"] == []