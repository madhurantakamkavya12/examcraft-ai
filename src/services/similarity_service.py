from difflib import SequenceMatcher
from typing import Dict, Optional
from sqlalchemy.orm import Session
from src.config import settings
from src.database.models import Question
from src.services.vector_service import compute_text_similarity


def check_duplicate_question(
    db: Session,
    subject_id: int,
    candidate_text: str,
    exclude_question_id: Optional[int] = None,
) -> Dict:
    query = db.query(Question).filter(Question.subject_id == subject_id)
    if exclude_question_id is not None:
        query = query.filter(Question.id != exclude_question_id)

    existing_questions = query.all()
    if not existing_questions:
        return {
            "similarity_score": 0.0,
            "is_duplicate_warning": False,
            "severity": "Unique",
            "matched_question_id": None,
            "matched_question_text": None,
        }

    norm_cand = " ".join(candidate_text.lower().split())
    best_score = 0.0
    best_q: Optional[Question] = None

    for q in existing_questions:
        norm_q = " ".join(q.question_text.lower().split())
        if norm_cand == norm_q:
            best_score = 1.0
            best_q = q
            break
        lex_score = SequenceMatcher(None, norm_cand, norm_q).ratio()
        sem_score = compute_text_similarity(candidate_text, q.question_text)
        score = max(lex_score, sem_score)
        if score > best_score:
            best_score = score
            best_q = q

    best_score = round(best_score, 4)
    threshold = settings.similarity_warning_threshold
    if best_score >= 0.92:
        severity = "Exact / Near-Exact Duplicate"
    elif best_score >= threshold:
        severity = "High Semantic Similarity"
    else:
        severity = "Unique"

    return {
        "similarity_score": best_score,
        "is_duplicate_warning": best_score >= threshold,
        "severity": severity,
        "matched_question_id": best_q.id if best_q else None,
        "matched_question_text": best_q.question_text if best_q else None,
    }