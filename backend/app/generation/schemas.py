
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AnswerStatus(str, Enum):
    """Outcome of an evidence-grounded answer."""

    ANSWERED = "answered"
    PARTIALLY_ANSWERED = "partially_answered"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class ClaimType(str, Enum):
    """Classification of a repository-history claim."""

    DOCUMENTED_FACT = "documented_fact"
    INFERENCE = "inference"


class EvidenceCitation(BaseModel):
    """Reference to an original repository evidence record."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    evidence_id: str = Field(min_length=1)
    source_type: str = Field(min_length=1)
    source_id: str = Field(min_length=1)


class AnswerClaim(BaseModel):
    """A factual statement with supporting evidence references."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    text: str = Field(min_length=1)
    claim_type: ClaimType
    citations: list[EvidenceCitation] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_citations(self):
        """Every factual claim must reference at least one source."""

        if not self.citations:
            raise ValueError(
                "Every answer claim must contain at least one citation."
            )

        evidence_ids = [
            citation.evidence_id
            for citation in self.citations
        ]

        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError(
                "Duplicate citations are not allowed within a claim."
            )

        return self


class GeneratedAnswer(BaseModel):
    """Structured response produced from repository evidence."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    status: AnswerStatus
    summary: str = Field(min_length=1)
    claims: list[AnswerClaim] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_answer_status(self):
        """Ensure the answer status matches its available claims."""

        if self.status == AnswerStatus.ANSWERED and not self.claims:
            raise ValueError(
                "An answered response must contain at least one claim."
            )

        if (
            self.status == AnswerStatus.PARTIALLY_ANSWERED
            and not self.claims
        ):
            raise ValueError(
                "A partially answered response must contain "
                "at least one supported claim."
            )

        if (
            self.status == AnswerStatus.INSUFFICIENT_EVIDENCE
            and self.claims
        ):
            raise ValueError(
                "An insufficient-evidence response cannot contain claims."
            )

        if (
            self.status == AnswerStatus.INSUFFICIENT_EVIDENCE
            and not self.limitations
        ):
            raise ValueError(
                "An insufficient-evidence response must explain "
                "why the evidence is insufficient."
            )

        return self
