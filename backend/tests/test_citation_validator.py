
import pytest

from backend.app.generation.citation_validator import (
    validate_answer_citations,
)
from backend.app.generation.schemas import (
    AnswerClaim,
    AnswerStatus,
    ClaimType,
    EvidenceCitation,
    GeneratedAnswer,
)

@pytest.fixture
def evidence_context():
    return {
        "schema_version": "1.0",
        "evidence_count": 2,
        "evidence": [
            {
                "evidence": {
                    "evidence_id": "ev_commit001",
                    "repository": "C:/RepoMind",
                    "source_type": "git_commit",
                    "source_id": "commit-001",
                    "content": "Implemented Git ingestion.",
                    "created_at": "2026-01-01",
                    "metadata": {"author_name": "Developer A"},
                },
                "retrieval": {"rrf_score": 0.03},
            },
            {
                "evidence": {
                    "evidence_id": "ev_file001",
                    "repository": "C:/RepoMind",
                    "source_type": "git_file_change",
                    "source_id": "change-001",
                    "content": "Added ingestion.py.",
                    "created_at": "2026-01-02",
                    "metadata": {"change_type": "added"},
                },
                "retrieval": {"rrf_score": 0.02},
            },
        ],
        "missing_evidence_ids": [],
        "truncated_count": 0,
    }

def make_answer(
    evidence_id="ev_commit001",
    source_type="git_commit",
    source_id="commit-001",
):
    return GeneratedAnswer(
        status=AnswerStatus.ANSWERED,
        summary="Git ingestion was implemented.",
        claims=[
            AnswerClaim(
                text="The project implemented Git ingestion.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[
                    EvidenceCitation(
                        evidence_id=evidence_id,
                        source_type=source_type,
                        source_id=source_id,
                    )
                ],
            )
        ],
    )

def test_valid_citation_passes_validation(evidence_context):
    answer = make_answer()

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is True
    assert result["validated_citation_count"] == 1
    assert result["total_citation_count"] == 1
    assert result["errors"] == []

def test_unknown_evidence_id_fails_validation(evidence_context):
    answer = make_answer(evidence_id="ev_unknown")

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is False
    assert result["validated_citation_count"] == 0
    assert result["errors"][0]["type"] == "unknown_evidence_id"

def test_source_type_mismatch_fails_validation(evidence_context):
    answer = make_answer(source_type="github_issue")

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is False
    assert any(
        error["type"] == "source_type_mismatch"
        for error in result["errors"]
    )

def test_source_id_mismatch_fails_validation(evidence_context):
    answer = make_answer(source_id="incorrect-commit")

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is False
    assert any(
        error["type"] == "source_id_mismatch"
        for error in result["errors"]
    )

def test_multiple_valid_citations_pass(evidence_context):
    answer = GeneratedAnswer(
        status=AnswerStatus.ANSWERED,
        summary="The project added Git ingestion.",
        claims=[
            AnswerClaim(
                text="A Git ingestion commit was introduced.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[
                    EvidenceCitation(
                        evidence_id="ev_commit001",
                        source_type="git_commit",
                        source_id="commit-001",
                    ),
                    EvidenceCitation(
                        evidence_id="ev_file001",
                        source_type="git_file_change",
                        source_id="change-001",
                    ),
                ],
            )
        ],
    )

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is True
    assert result["validated_citation_count"] == 2
    assert result["total_citation_count"] == 2

def test_multiple_claims_are_validated(evidence_context):
    answer = GeneratedAnswer(
        status=AnswerStatus.ANSWERED,
        summary="Git ingestion was implemented and its file was added.",
        claims=[
            AnswerClaim(
                text="Git ingestion was implemented.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[
                    EvidenceCitation(
                        evidence_id="ev_commit001",
                        source_type="git_commit",
                        source_id="commit-001",
                    )
                ],
            ),
            AnswerClaim(
                text="An ingestion file was added.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[
                    EvidenceCitation(
                        evidence_id="ev_file001",
                        source_type="git_file_change",
                        source_id="change-001",
                    )
                ],
            ),
        ],
    )

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is True
    assert result["validated_citation_count"] == 2
    assert result["total_citation_count"] == 2

def test_duplicate_context_evidence_is_reported(evidence_context):
    duplicate = evidence_context["evidence"][0].copy()
    evidence_context["evidence"].append(duplicate)

    answer = make_answer()

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is False
    assert any(
        error["type"] == "duplicate_context_evidence"
        for error in result["errors"]
    )

def test_malformed_context_entry_is_reported(evidence_context):
    evidence_context["evidence"].append("invalid entry")

    answer = make_answer()

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is False
    assert any(
        error["type"] == "invalid_context_record"
        for error in result["errors"]
    )

def test_context_record_without_evidence_id_is_reported(
    evidence_context,
):
    evidence_context["evidence"].append({
        "evidence": {
            "source_type": "git_commit",
            "source_id": "commit-002",
        },
        "retrieval": {},
    })

    answer = make_answer()

    result = validate_answer_citations(
        answer,
        evidence_context,
    )

    assert result["is_valid"] is False
    assert any(
        error["type"] == "invalid_context_record"
        for error in result["errors"]
    )

def test_insufficient_evidence_answer_passes_without_citations():
    answer = GeneratedAnswer(
        status=AnswerStatus.INSUFFICIENT_EVIDENCE,
        summary="There is insufficient evidence to answer this question.",
        claims=[],
        limitations=["No relevant historical evidence was found."],
    )

    result = validate_answer_citations(
        answer,
        {
            "evidence_count": 0,
            "evidence": [],
        },
    )

    assert result["is_valid"] is True
    assert result["validated_citation_count"] == 0
    assert result["total_citation_count"] == 0
    assert result["errors"] == []

def test_invalid_answer_type_raises_error(evidence_context):
    with pytest.raises(TypeError):
        validate_answer_citations(
            {"summary": "Not a GeneratedAnswer"},
            evidence_context,
        )

def test_invalid_context_type_raises_error():
    answer = make_answer()

    with pytest.raises(TypeError):
        validate_answer_citations(answer, [])

def test_context_requires_evidence_list():
    answer = make_answer()

    with pytest.raises(ValueError):
        validate_answer_citations(
            answer,
            {"evidence_count": 0},
        )