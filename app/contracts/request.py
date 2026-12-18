"""API input contracts — structural validation only (HTTP 422)."""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.contracts.money import MoneyEURWeekly


class ResidencyDeclaration(BaseModel):
    ordinarily_resident_in_ireland: bool
    intends_to_remain_at_least_one_year: bool


class MaritalLivingSituation(StrEnum):
    SINGLE_LIVING_ALONE = "single_living_alone"
    SINGLE_LIVING_WITH_FAMILY = "single_living_with_family"
    MARRIED_OR_COHABITING = "married_or_cohabiting"
    SINGLE_PARENT = "single_parent"


class DependantChild(BaseModel):
    age_years: Annotated[int, Field(ge=0, le=120)]
    financially_dependent: bool = True
    in_full_time_third_level_not_grant_aided: bool = False


class AllowableExpenseLine(BaseModel):
    """category maps to ingested expense taxonomy id, not free text."""

    category: Annotated[str, Field(min_length=1, max_length=128)]
    amount_weekly: MoneyEURWeekly
    government_allowance_weekly: MoneyEURWeekly = Field(default=Decimal("0"))

    @model_validator(mode="after")
    def allowance_not_exceed_total(self) -> AllowableExpenseLine:
        if self.government_allowance_weekly > self.amount_weekly:
            raise ValueError("government_allowance_weekly cannot exceed amount_weekly")
        return self


class IncomeComponents(BaseModel):
    net_weekly_income_after_tax_prsi_usc: MoneyEURWeekly


class EligibilityRequest(BaseModel):
    """
    Structurally valid request shape.
    Means-test-required fields may be omitted; use domain completeness checks before reasoning.
    v1: no user_notes field.
    """

    schema_version: Literal["1.0.0"] = "1.0.0"
    request_id: UUID
    scheme: Literal["gp_visit_card"] = "gp_visit_card"
    residency: ResidencyDeclaration
    age_years: Annotated[int, Field(ge=0, le=120)]
    receives_carers_benefit_or_allowance: bool = False
    marital_living: MaritalLivingSituation | None = None
    dependants: list[DependantChild] = Field(default_factory=list)
    income: IncomeComponents | None = None
    allowable_expenses: list[AllowableExpenseLine] = Field(default_factory=list)

    @field_validator("allowable_expenses")
    @classmethod
    def unique_expense_categories(
        cls, lines: list[AllowableExpenseLine]
    ) -> list[AllowableExpenseLine]:
        categories = [line.category for line in lines]
        if len(categories) != len(set(categories)):
            raise ValueError("duplicate expense category ids in allowable_expenses")
        return lines


class EligibilityRequestEnvelope(BaseModel):
    data: EligibilityRequest
    client_version: str | None = None
