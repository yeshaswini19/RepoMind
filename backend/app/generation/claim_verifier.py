
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.generation.citation_validator import (
    validate_answer_citations,
)
from backend.app.generation.schemas import GeneratedAnswer


class ClaimVerificationStatus(str, Enum):
    """Possible outcomes of factual claim verification."""

    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class ClaimVerificationResult(BaseModel):
    """Auditable verification result for one factual claim."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    claim: str = Field(min_length=1)
    status: ClaimVerificationStatus
    explanation: str = Field(min_length=1)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_verification_result(self):
        """Ensure verdicts have consistent evidence references."""

        supporting = set(self.supporting_evidence_ids)
        contradicting = set(self.contradicting_evidence_ids)

        if len(supporting) != len(self.supporting_evidence_ids):
            raise ValueError(
                "Duplicate supporting evidence IDs are not allowed."
            )

        if len(contradicting) != len(self.contradicting_evidence_ids):
            raise ValueError(
                "Duplicate contradicting evidence IDs are not allowed."
            )

        if supporting.intersection(contradicting):
            raise ValueError(
                "An evidence record cannot be both supporting "
                "and contradicting."
            )

        if (
            self.status == ClaimVerificationStatus.SUPPORTED
            and not supporting
        ):
            raise ValueError(
                "A supported claim must have supporting evidence."
            )

        if (
            self.status == ClaimVerificationStatus.CONTRADICTED
            and not contradicting
        ):
            raise ValueError(
                "A contradicted claim must have contradicting evidence."
            )

        if (
            self.status == ClaimVerificationStatus.INSUFFICIENT_EVIDENCE
            and (supporting or contradicting)
        ):
            raise ValueError(
                "An insufficient-evidence result cannot contain "
                "supporting or contradicting evidence IDs."
            )

        return self


ClaimJudge = Callable[
    [str, list[dict[str, Any]]],
    dict[str, Any],
]


def verify_answer_claims(
    answer: GeneratedAnswer,
    evidence_context: dict[str, Any],
    judge: ClaimJudge,
) -> list[ClaimVerificationResult]:
    """
    Verify every answer claim using its cited evidence.

    The judge is injected so the verification logic remains independent
    of any particular LLM provider.

    The judge must return:
        {
            "status": "supported",
            "explanation": "The evidence establishes the claim.",
            "supporting_evidence_ids": ["ev_example"],
            "contradicting_evidence_ids": []
        }

    The function validates the judge's output and ensures that all
    referenced evidence IDs belong to the claim's original citations.
    """

    if not isinstance(answer, GeneratedAnswer):
        raise TypeError("answer must be a GeneratedAnswer instance.")

    if not isinstance(evidence_context, dict):
        raise TypeError("evidence_context must be a dictionary.")

    if not callable(judge):
        raise TypeError("judge must be callable.")

    citation_report = validate_answer_citations(
        answer=answer,
        evidence_context=evidence_context,
    )

    if not citation_report["is_valid"]:
        raise ValueError(
            "Cannot verify claims because citation validation failed."
        )

    context_evidence = evidence_context["evidence"]

    evidence_by_id = {
        item["evidence"]["evidence_id"]: item["evidence"]
        for item in context_evidence
    }

    verification_results: list[ClaimVerificationResult] = []

    for claim in answer.claims:
        # Preserve the original citation order for reproducible inputs.
        cited_ids = [
            citation.evidence_id
            for citation in claim.citations
        ]
        cited_id_set = set(cited_ids)

        cited_evidence = [
            evidence_by_id[evidence_id]
            for evidence_id in cited_ids
        ]

        raw_result = judge(
            claim.text,
            cited_evidence,
        )

        if not isinstance(raw_result, dict):
            raise TypeError(
                "The claim judge must return a dictionary."
            )

        result = ClaimVerificationResult(
            claim=claim.text,
            **raw_result,
        )

        referenced_ids = (
            set(result.supporting_evidence_ids)
            | set(result.contradicting_evidence_ids)
        )

        if not referenced_ids.issubset(cited_id_set):
            raise ValueError(
                "The claim judge referenced evidence that was not "
                "cited by the original claim."
            )

        verification_results.append(result)

    return verification_results
