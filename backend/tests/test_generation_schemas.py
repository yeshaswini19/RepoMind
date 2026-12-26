
import pytest
from pydantic import ValidationError

from backend.app.generation.schemas import (
    AnswerClaim,
    AnswerStatus,
    ClaimType,
    EvidenceCitation,
    GeneratedAnswer,
)


@pytest.fixture
def citation():
    return EvidenceCitation(
        evidence_id="ev_test001",
        source_type="git_commit",
        source_id="commit-001",
    )


def test_evidence_citation_creation(citation):
    assert citation.evidence_id == "ev_test001"
    assert citation.source_type == "git_commit"
    assert citation.source_id == "commit-001"


def test_evidence_citation_rejects_empty_evidence_id():
    with pytest.raises(ValidationError):
        EvidenceCitation(
            evidence_id="",
            source_type="git_commit",
            source_id="commit-001",
        )


def test_answer_claim_requires_citation():
    with pytest.raises(ValidationError):
        AnswerClaim(
            text="Git ingestion was implemented.",
            claim_type=ClaimType.DOCUMENTED_FACT,
            citations=[],
        )


def test_answer_claim_accepts_valid_citation(citation):
    claim = AnswerClaim(
        text="Git ingestion was implemented.",
        claim_type=ClaimType.DOCUMENTED_FACT,
        citations=[citation],
    )

    assert claim.text == "Git ingestion was implemented."
    assert claim.claim_type == ClaimType.DOCUMENTED_FACT
    assert len(claim.citations) == 1


def test_answer_claim_accepts_inference(citation):
    claim = AnswerClaim(
        text="The ingestion module may have been introduced "
        "to simplify repository processing.",
        claim_type=ClaimType.INFERENCE,
        citations=[citation],
    )

    assert claim.claim_type == ClaimType.INFERENCE


def test_answer_claim_requires_claim_type(citation):
    with pytest.raises(ValidationError):
        AnswerClaim(
            text="Git ingestion was implemented.",
            citations=[citation],
        )


def test_answer_claim_rejects_invalid_claim_type(citation):
    with pytest.raises(ValidationError):
        AnswerClaim(
            text="Git ingestion was implemented.",
            claim_type="assumption",
            citations=[citation],
        )


def test_answer_claim_rejects_duplicate_citations(citation):
    with pytest.raises(ValidationError):
        AnswerClaim(
            text="Git ingestion was implemented.",
            claim_type=ClaimType.DOCUMENTED_FACT,
            citations=[citation, citation],
        )


def test_answered_response_requires_claims():
    with pytest.raises(ValidationError):
        GeneratedAnswer(
            status=AnswerStatus.ANSWERED,
            summary="Git ingestion was implemented.",
            claims=[],
        )


def test_valid_answered_response(citation):
    answer = GeneratedAnswer(
        status=AnswerStatus.ANSWERED,
        summary="Git ingestion was implemented.",
        claims=[
            AnswerClaim(
                text="The project introduced a Git ingestion module.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[citation],
            )
        ],
    )

    assert answer.status == AnswerStatus.ANSWERED
    assert len(answer.claims) == 1
    assert answer.claims[0].claim_type == ClaimType.DOCUMENTED_FACT


def test_valid_partially_answered_response(citation):
    answer = GeneratedAnswer(
        status=AnswerStatus.PARTIALLY_ANSWERED,
        summary="Some aspects are supported by the available evidence.",
        claims=[
            AnswerClaim(
                text="The project introduced a Git ingestion module.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[citation],
            )
        ],
        limitations=["The evidence does not explain every design decision."],
    )

    assert answer.status == AnswerStatus.PARTIALLY_ANSWERED


def test_partially_answered_response_requires_claims():
    with pytest.raises(ValidationError):
        GeneratedAnswer(
            status=AnswerStatus.PARTIALLY_ANSWERED,
            summary="Some information is available.",
            claims=[],
        )


def test_valid_insufficient_evidence_response():
    answer = GeneratedAnswer(
        status=AnswerStatus.INSUFFICIENT_EVIDENCE,
        summary="There is insufficient evidence to answer this question.",
        claims=[],
        limitations=["No relevant historical discussion was found."],
    )

    assert answer.status == AnswerStatus.INSUFFICIENT_EVIDENCE
    assert answer.claims == []


def test_insufficient_evidence_requires_limitation():
    with pytest.raises(ValidationError):
        GeneratedAnswer(
            status=AnswerStatus.INSUFFICIENT_EVIDENCE,
            summary="There is insufficient evidence.",
            claims=[],
            limitations=[],
        )


def test_insufficient_evidence_rejects_claims(citation):
    with pytest.raises(ValidationError):
        GeneratedAnswer(
            status=AnswerStatus.INSUFFICIENT_EVIDENCE,
            summary="There is insufficient evidence.",
            claims=[
                AnswerClaim(
                    text="Git ingestion was implemented.",
                    claim_type=ClaimType.DOCUMENTED_FACT,
                    citations=[citation],
                )
            ],
            limitations=["Evidence is incomplete."],
        )


def test_answer_rejects_unexpected_fields(citation):
    with pytest.raises(ValidationError):
        GeneratedAnswer(
            status=AnswerStatus.ANSWERED,
            summary="Git ingestion was implemented.",
            claims=[
                AnswerClaim(
                    text="A Git ingestion module was introduced.",
                    claim_type=ClaimType.DOCUMENTED_FACT,
                    citations=[citation],
                )
            ],
            unexpected_field="not allowed",
        )
