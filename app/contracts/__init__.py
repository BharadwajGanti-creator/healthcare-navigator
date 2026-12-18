"""Public contract surface."""

from app.contracts.common import (
    ErrorCode,
    EvidenceGateResult,
    EvidenceReasonCode,
    OutcomeClass,
    WorkflowError,
)
from app.contracts.evidence import (
    ApprovalRecord,
    ApprovalStatus,
    AuthorityTier,
    CorpusFreshnessStatus,
    EvidenceChunk,
    EvidencePack,
    IngestedRuleSet,
    SourceSnapshot,
)
from app.contracts.graph import GraphState, RoutingDecision
from app.contracts.ingestion import IngestionJobRequest, IngestionJobResult
from app.contracts.reasoning import Citation, IncomeThresholdComparison, ReasoningOutcome
from app.contracts.request import EligibilityRequest, EligibilityRequestEnvelope
from app.contracts.response import ApiErrorResponse, EligibilityResponse, FallbackResponse

__all__ = [
    "ApiErrorResponse",
    "ApprovalRecord",
    "ApprovalStatus",
    "AuthorityTier",
    "Citation",
    "CorpusFreshnessStatus",
    "EligibilityRequest",
    "EligibilityRequestEnvelope",
    "EligibilityResponse",
    "ErrorCode",
    "EvidenceChunk",
    "EvidenceGateResult",
    "EvidencePack",
    "EvidenceReasonCode",
    "FallbackResponse",
    "GraphState",
    "IncomeThresholdComparison",
    "IngestedRuleSet",
    "IngestionJobRequest",
    "IngestionJobResult",
    "OutcomeClass",
    "ReasoningOutcome",
    "RoutingDecision",
    "SourceSnapshot",
    "WorkflowError",
]
