
from pathlib import Path
from typing import Any, Callable

from backend.app.generation.answer_generator import (
    AnswerProvider,
    generate_answer,
)
from backend.app.generation.citation_validator import (
    validate_answer_citations,
)
from backend.app.generation.claim_verifier import (
    ClaimJudge,
    ClaimVerificationStatus,
    verify_answer_claims,
)
from backend.app.generation.context_builder import (
    build_evidence_context,
)
from backend.app.generation.schemas import (
    AnswerClaim,
    AnswerStatus,
    GeneratedAnswer,
)
from backend.app.retrieval.hybrid_search import search_hybrid_index


class GenerationPipelineError(Exception):
    """Raised when the evidence-grounded generation pipeline fails."""


Retriever = Callable[..., list[dict[str, Any]]]


def _build_final_answer(
    answer: GeneratedAnswer,
    verification_results: list,
) -> tuple[GeneratedAnswer, list[str]]:
    """
    Keep only claims verified as supported.

    Contradicted and insufficiently supported claims are excluded
    from the final answer.

    The original answer and verification results remain available
    in the pipeline report for auditing.
    """

    if len(answer.claims) != len(verification_results):
        raise GenerationPipelineError(
            "The number of verification results does not match "
            "the number of generated claims."
        )

    supported_claims: list[AnswerClaim] = []
    rejected_claims: list[str] = []

    for claim, verification in zip(
        answer.claims,
        verification_results,
    ):
        if verification.status == ClaimVerificationStatus.SUPPORTED:
            supported_claims.append(claim)
        else:
            rejected_claims.append(claim.text)

    if not rejected_claims:
        return answer, rejected_claims

    limitations = list(answer.limitations)
    limitations.append(
        f"{len(rejected_claims)} generated claim(s) were excluded "
        "because the available evidence did not support them."
    )

    if supported_claims:
        final_answer = GeneratedAnswer(
            status=AnswerStatus.PARTIALLY_ANSWERED,
            summary=(
                "The following statements are supported by the "
                "available repository evidence. Some generated "
                "claims were excluded during verification."
            ),
            claims=supported_claims,
            limitations=limitations,
        )
    else:
        final_answer = GeneratedAnswer(
            status=AnswerStatus.INSUFFICIENT_EVIDENCE,
            summary=(
                "The available repository evidence could not "
                "support any of the generated claims."
            ),
            claims=[],
            limitations=limitations,
        )

    return final_answer, rejected_claims


def run_generation_pipeline(
    repository_path: str | Path,
    question: str,
    provider: AnswerProvider,
    judge: ClaimJudge,
    limit: int = 10,
    max_evidence: int = 10,
    include_github: bool = True,
    model_name: str | None = None,
    retriever: Retriever | None = None,
) -> dict[str, Any]:
    """
    Run the complete evidence-grounded answer generation workflow.

    Workflow:
    1. Retrieve relevant evidence using hybrid search.
    2. Build a complete evidence context.
    3. Generate a structured answer.
    4. Validate citation identities.
    5. Verify every factual claim.
    6. Exclude claims that are not supported.

    The answer provider, claim judge and retriever are injectable.
    """

    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string.")

    if not isinstance(provider, Callable):
        raise TypeError("provider must be callable.")

    if not isinstance(judge, Callable):
        raise TypeError("judge must be callable.")

    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("limit must be a positive integer.")

    if (
        isinstance(max_evidence, bool)
        or not isinstance(max_evidence, int)
        or max_evidence <= 0
    ):
        raise ValueError("max_evidence must be a positive integer.")

    if not isinstance(include_github, bool):
        raise TypeError("include_github must be a boolean.")

    if retriever is not None and not callable(retriever):
        raise TypeError("retriever must be callable.")

    active_retriever = retriever or search_hybrid_index

    # 1. Retrieve relevant evidence.
    retrieval_results = active_retriever(
        repository_path=repository_path,
        query=question,
        limit=limit,
        model_name=model_name,
    )

    if not isinstance(retrieval_results, list):
        raise GenerationPipelineError(
            "The retriever must return a list of evidence results."
        )

    # 2. Rehydrate complete evidence records.
    evidence_context = build_evidence_context(
        repository_path=repository_path,
        retrieval_results=retrieval_results,
        max_evidence=max_evidence,
        include_github=include_github,
    )

    # 3. Generate a structured answer.
    generated_answer = generate_answer(
        question=question,
        evidence_context=evidence_context,
        provider=provider,
    )

    # 4. Validate citation identity.
    citation_report = validate_answer_citations(
        answer=generated_answer,
        evidence_context=evidence_context,
    )

    if not citation_report["is_valid"]:
        raise GenerationPipelineError(
            "Generated answer contains invalid citations."
        )

    # 5. Verify factual claims.
    verification_results = verify_answer_claims(
        answer=generated_answer,
        evidence_context=evidence_context,
        judge=judge,
    )

    # 6. Exclude claims that are not supported.
    final_answer, rejected_claims = _build_final_answer(
        answer=generated_answer,
        verification_results=verification_results,
    )

    return {
        "question": question,
        "retrieval_count": len(retrieval_results),
        "evidence_count": evidence_context["evidence_count"],
        "missing_evidence_ids": evidence_context[
            "missing_evidence_ids"
        ],
        "truncated_count": evidence_context["truncated_count"],
        "generated_answer": generated_answer.model_dump(mode="json"),
        "citation_validation": citation_report,
        "claim_verifications": [
            result.model_dump(mode="json")
            for result in verification_results
        ],
        "rejected_claims": rejected_claims,
        "final_answer": final_answer.model_dump(mode="json"),
    }
