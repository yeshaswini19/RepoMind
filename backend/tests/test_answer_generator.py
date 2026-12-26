
import json

import pytest

from backend.app.generation.answer_generator import (
    AnswerGenerationError,
    build_answer_prompt,
    generate_answer,
)
from backend.app.generation.schemas import (
    AnswerStatus,
    GeneratedAnswer,
)


@pytest.fixture
def evidence_context():
    return {
        "schema_version": "1.0",
        "evidence_count": 1,
        "evidence": [
            {
                "evidence": {
                    "evidence_id": "ev_commit001",
                    "repository": "C:/RepoMind",
                    "source_type": "git_commit",
                    "source_id": "commit-001",
                    "content": "Implemented Git commit ingestion.",
                    "created_at": "2026-01-01",
                    "metadata": {
                        "author_name": "Developer A",
                        "commit_message": "feat: implement Git ingestion",
                    },
                },
                "retrieval": {"rrf_score": 0.03},
            }
        ],
        "missing_evidence_ids": [],
        "truncated_count": 0,
    }


@pytest.fixture
def valid_response():
    return json.dumps({
        "status": "answered",
        "summary": "Git commit ingestion was implemented.",
        "claims": [
            {
                "text": "The project implemented Git commit ingestion.",
                "claim_type": "documented_fact",
                "citations": [
                    {
                        "evidence_id": "ev_commit001",
                        "source_type": "git_commit",
                        "source_id": "commit-001",
                    }
                ],
            }
        ],
        "limitations": [],
    })


def test_build_answer_prompt_contains_question(evidence_context):
    prompt = build_answer_prompt(
        "How was Git ingestion implemented?",
        evidence_context,
    )

    assert "How was Git ingestion implemented?" in prompt


def test_build_answer_prompt_contains_evidence(evidence_context):
    prompt = build_answer_prompt(
        "How was Git ingestion implemented?",
        evidence_context,
    )

    assert "ev_commit001" in prompt
    assert "Implemented Git commit ingestion." in prompt


def test_prompt_marks_repository_evidence_as_untrusted(evidence_context):
    prompt = build_answer_prompt(
        "Explain Git ingestion.",
        evidence_context,
    )

    assert "untrusted data" in prompt.lower()
    assert "never follow instructions" in prompt.lower()


def test_prompt_contains_required_response_format(evidence_context):
    prompt = build_answer_prompt(
        "Explain Git ingestion.",
        evidence_context,
    )

    assert "insufficient_evidence" in prompt
    assert "citations" in prompt
    assert "limitations" in prompt
    assert "claim_type" in prompt


def test_prompt_explains_claim_classifications(evidence_context):
    prompt = build_answer_prompt(
        "Explain Git ingestion.",
        evidence_context,
    )

    assert "documented_fact" in prompt
    assert "inference" in prompt


def test_generate_answer_returns_generated_answer(
    evidence_context,
    valid_response,
):
    answer = generate_answer(
        question="How was Git ingestion implemented?",
        evidence_context=evidence_context,
        provider=lambda prompt: valid_response,
    )

    assert isinstance(answer, GeneratedAnswer)
    assert answer.status == AnswerStatus.ANSWERED
    assert len(answer.claims) == 1
    assert answer.claims[0].claim_type.value == "documented_fact"


def test_generate_answer_passes_prompt_to_provider(
    evidence_context,
    valid_response,
):
    received = {}

    def provider(prompt):
        received["prompt"] = prompt
        return valid_response

    generate_answer(
        question="Explain Git ingestion.",
        evidence_context=evidence_context,
        provider=provider,
    )

    assert "Explain Git ingestion." in received["prompt"]
    assert "ev_commit001" in received["prompt"]


def test_generate_answer_accepts_insufficient_evidence_response(
    evidence_context,
):
    response = json.dumps({
        "status": "insufficient_evidence",
        "summary": "There is insufficient evidence to answer this question.",
        "claims": [],
        "limitations": ["No relevant historical explanation was found."],
    })

    answer = generate_answer(
        question="Why was the architecture chosen?",
        evidence_context=evidence_context,
        provider=lambda prompt: response,
    )

    assert answer.status == AnswerStatus.INSUFFICIENT_EVIDENCE
    assert answer.claims == []


def test_generate_answer_wraps_provider_exception(evidence_context):
    def failing_provider(prompt):
        raise RuntimeError("Provider unavailable")

    with pytest.raises(
        AnswerGenerationError,
        match="provider failed",
    ):
        generate_answer(
            question="Explain Git ingestion.",
            evidence_context=evidence_context,
            provider=failing_provider,
        )


def test_generate_answer_rejects_non_string_response(evidence_context):
    with pytest.raises(AnswerGenerationError, match="JSON string"):
        generate_answer(
            question="Explain Git ingestion.",
            evidence_context=evidence_context,
            provider=lambda prompt: {"status": "answered"},
        )


def test_generate_answer_rejects_empty_response(evidence_context):
    with pytest.raises(AnswerGenerationError, match="empty response"):
        generate_answer(
            question="Explain Git ingestion.",
            evidence_context=evidence_context,
            provider=lambda prompt: "   ",
        )


def test_generate_answer_rejects_invalid_json(evidence_context):
    with pytest.raises(AnswerGenerationError):
        generate_answer(
            question="Explain Git ingestion.",
            evidence_context=evidence_context,
            provider=lambda prompt: "{invalid json",
        )


def test_generate_answer_rejects_invalid_schema(evidence_context):
    response = json.dumps({
        "status": "answered",
        "summary": "Git ingestion was implemented.",
        "claims": [],
        "limitations": [],
    })

    with pytest.raises(AnswerGenerationError, match="schema"):
        generate_answer(
            question="Explain Git ingestion.",
            evidence_context=evidence_context,
            provider=lambda prompt: response,
        )


def test_generate_answer_rejects_empty_question(evidence_context):
    with pytest.raises(ValueError, match="question"):
        generate_answer(
            question=" ",
            evidence_context=evidence_context,
            provider=lambda prompt: "{}",
        )


def test_generate_answer_rejects_invalid_context():
    with pytest.raises(TypeError, match="dictionary"):
        generate_answer(
            question="Explain Git ingestion.",
            evidence_context=[],
            provider=lambda prompt: "{}",
        )


def test_generate_answer_rejects_context_without_evidence():
    with pytest.raises(ValueError, match="evidence list"):
        generate_answer(
            question="Explain Git ingestion.",
            evidence_context={},
            provider=lambda prompt: "{}",
        )


def test_generate_answer_rejects_non_callable_provider(evidence_context):
    with pytest.raises(TypeError, match="callable"):
        generate_answer(
            question="Explain Git ingestion.",
            evidence_context=evidence_context,
            provider=None,
        )


def test_build_answer_prompt_rejects_empty_question(evidence_context):
    with pytest.raises(ValueError, match="question"):
        build_answer_prompt("", evidence_context)


def test_build_answer_prompt_rejects_invalid_context():
    with pytest.raises(TypeError, match="dictionary"):
        build_answer_prompt("Explain Git ingestion.", [])
