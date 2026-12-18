from app.api.logging_redact import redact_payload


def test_redacts_nested_income():
    payload = {
        "income": {"net_weekly_income_after_tax_prsi_usc": "123.45"},
        "allowable_expenses": [{"amount_weekly": "10"}],
    }
    out = redact_payload(payload)
    assert out["income"] == "[REDACTED]"
    assert out["allowable_expenses"][0]["amount_weekly"] == "[REDACTED]"