
from typing import Any

from backend.app.generation.schemas import GeneratedAnswer


def validate_answer_citations(
    answer: GeneratedAnswer,
    evidence_context: dict[str, Any],
) -> dict[str, Any]:
    """
    Validate answer citations against the supplied evidence context.

    Checks:
    - Every cited evidence ID exists in the supplied context.
    - Citation source_type matches the original evidence.
    - Citation source_id matches the original evidence.

    This function validates citation identity, not factual claim support.
    """

    if not isinstance(answer, GeneratedAnswer):
        raise TypeError("answer must be a GeneratedAnswer instance.")

    if not isinstance(evidence_context, dict):
        raise TypeError("evidence_context must be a dictionary.")

    context_evidence = evidence_context.get("evidence")

    if not isinstance(context_evidence, list):
        raise ValueError(
            "evidence_context must contain an evidence list."
        )

    # Build a lookup of evidence records supplied to the generator.
    evidence_by_id: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, Any]] = []

    for index, item in enumerate(context_evidence):
        if not isinstance(item, dict):
            errors.append({
                "type": "invalid_context_record",
                "context_index": index,
                "message": "Context evidence entry must be a dictionary.",
            })
            continue

        record = item.get("evidence")

        if not isinstance(record, dict):
            errors.append({
                "type": "invalid_context_record",
                "context_index": index,
                "message": "Context entry must contain an evidence dictionary.",
            })
            continue

        evidence_id = record.get("evidence_id")

        if not isinstance(evidence_id, str) or not evidence_id.strip():
            errors.append({
                "type": "invalid_context_record",
                "context_index": index,
                "message": "Context evidence must contain a valid evidence_id.",
            })
            continue

        if evidence_id in evidence_by_id:
            errors.append({
                "type": "duplicate_context_evidence",
                "evidence_id": evidence_id,
                "context_index": index,
                "message": "Duplicate evidence ID found in context.",
            })
            continue

        evidence_by_id[evidence_id] = record

    validated_citation_count = 0

    # Validate every citation against the supplied context.
    for claim_index, claim in enumerate(answer.claims):
        for citation in claim.citations:
            original = evidence_by_id.get(citation.evidence_id)

            if original is None:
                errors.append({
                    "type": "unknown_evidence_id",
                    "claim_index": claim_index,
                    "evidence_id": citation.evidence_id,
                    "message": (
                        "Citation references evidence not supplied "
                        "in the context."
                    ),
                })
                continue

            identity_matches = True

            if citation.source_type != original.get("source_type"):
                identity_matches = False
                errors.append({
                    "type": "source_type_mismatch",
                    "claim_index": claim_index,
                    "evidence_id": citation.evidence_id,
                    "expected": original.get("source_type"),
                    "received": citation.source_type,
                    "message": "Citation source_type does not match evidence.",
                })

            if citation.source_id != original.get("source_id"):
                identity_matches = False
                errors.append({
                    "type": "source_id_mismatch",
                    "claim_index": claim_index,
                    "evidence_id": citation.evidence_id,
                    "expected": original.get("source_id"),
                    "received": citation.source_id,
                    "message": "Citation source_id does not match evidence.",
                })

            if identity_matches:
                validated_citation_count += 1

    return {
        "is_valid": len(errors) == 0,
        "validated_citation_count": validated_citation_count,
        "total_citation_count": sum(
            len(claim.citations)
            for claim in answer.claims
        ),
        "errors": errors,
    }
