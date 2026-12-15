from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from src.database.models import Document, Question, QuestionOption, QuestionSource, Topic
from src.services import ai_service, similarity_service
from src.services.document_service import chunk_text
from src.services.vector_service import VectorService, retrieve_chunks_tfidf


def _retrieve_subject_passages(
    db: Session,
    vector_service: VectorService,
    query: str,
    subject_id: int,
    document_id: Optional[int] = None,
    top_k: int = 5,
) -> List[Dict]:
    retrieved = vector_service.retrieve_relevant_chunks(
        query=query, subject_id=subject_id, top_k=top_k, document_id=document_id
    )
    if retrieved:
        return retrieved

    # Reliable TF-IDF fallback over PostgreSQL stored document text
    doc_query = db.query(Document).filter(Document.subject_id == subject_id)
    if document_id is not None:
        specific = doc_query.filter(Document.id == document_id).all()
        docs = specific if specific else doc_query.all()
    else:
        docs = doc_query.all()

    chunk_pool: List[Dict] = []
    for d in docs:
        for i, ch in enumerate(chunk_text(d.raw_text)):
            chunk_pool.append(
                {
                    "chunk_id": f"doc_{d.id}_chunk_{i}",
                    "text": ch,
                    "document_id": d.id,
                    "filename": d.filename,
                    "score": 0.5,
                }
            )
    return retrieve_chunks_tfidf(query, chunk_pool, top_k=top_k)


def generate_and_verify_questions(
    db: Session,
    vector_service: VectorService,
    subject_id: int,
    subject_name: str,
    topic: Topic,
    question_type: str,
    difficulty: str,
    num_questions: int,
    marks: int,
) -> List[Dict]:
    query = f"{topic.unit_title} {topic.topic_name} {' '.join(topic.keywords or [])}"
    retrieved = _retrieve_subject_passages(
        db, vector_service, query=query, subject_id=subject_id, document_id=topic.document_id, top_k=5
    )

    if not retrieved:
        raise ValueError("No academic document content found for this subject. Please upload a document first.")

    passages = [r["text"] for r in retrieved]
    batch = ai_service.generate_questions_with_rag(
        context_passages=passages,
        subject_name=subject_name,
        unit_title=topic.unit_title,
        topic_name=topic.topic_name,
        question_type=question_type,
        difficulty=difficulty,
        num_questions=num_questions,
        marks=marks,
    )

    drafts: List[Dict] = []
    for item in batch.questions:
        q_retrieved = _retrieve_subject_passages(
            db,
            vector_service,
            query=f"{item.question_text} {item.reference_answer}",
            subject_id=subject_id,
            top_k=3,
        ) or retrieved[:3]

        ver = ai_service.verify_question_against_sources(
            question_text=item.question_text,
            reference_answer=item.reference_answer,
            retrieved_passages=q_retrieved,
        )
        dup = similarity_service.check_duplicate_question(
            db=db, subject_id=subject_id, candidate_text=item.question_text
        )

        top_src = q_retrieved[0]
        drafts.append(
            {
                "question_text": item.question_text,
                "question_type": item.question_type,
                "difficulty": item.difficulty,
                "bloom_level": item.bloom_level,
                "marks": marks,
                "reference_answer": item.reference_answer,
                "explanation": item.explanation,
                "marking_rubric": item.marking_rubric,
                "options": [o.model_dump() for o in item.options],
                "verification_status": ver.verification_status,
                "verification_notes": f"{ver.reasoning} (Confidence: {ver.confidence:.2f})",
                "supporting_quote": ver.supporting_quote or item.source_quote,
                "source_passage": top_src["text"],
                "source_document_id": top_src.get("document_id"),
                "source_chunk_id": top_src.get("chunk_id", ""),
                "retrieval_score": top_src.get("score", 0.0),
                "duplicate_check": dup,
            }
        )
    return drafts


def save_question_to_bank(
    db: Session,
    vector_service: VectorService,
    subject_id: int,
    topic_id: Optional[int],
    user_id: int,
    draft: Dict,
    status: str = "Pending",
    is_practice: bool = False,
) -> Question:
    dup = draft.get("duplicate_check", {})
    q = Question(
        subject_id=subject_id,
        topic_id=topic_id,
        created_by=user_id,
        question_text=draft["question_text"].strip(),
        question_type=draft["question_type"],
        difficulty=draft["difficulty"],
        bloom_level=draft["bloom_level"],
        marks=int(draft.get("marks", 2)),
        reference_answer=draft["reference_answer"].strip(),
        explanation=draft.get("explanation", ""),
        marking_rubric=draft.get("marking_rubric", ""),
        status=status,
        verification_status=draft.get("verification_status", "Needs Review"),
        verification_notes=draft.get("verification_notes", ""),
        similarity_score=float(dup.get("similarity_score", 0.0)),
        similar_question_id=dup.get("matched_question_id"),
        is_practice=is_practice,
    )
    db.add(q)
    db.flush()

    if q.question_type == "MCQ":
        for opt in draft.get("options", []):
            db.add(
                QuestionOption(
                    question_id=q.id,
                    option_label=opt["label"],
                    option_text=opt["text"],
                    is_correct=bool(opt["is_correct"]),
                )
            )

    if draft.get("source_passage"):
        db.add(
            QuestionSource(
                question_id=q.id,
                document_id=draft.get("source_document_id"),
                chunk_id=draft.get("source_chunk_id", ""),
                source_passage=draft["source_passage"],
                retrieval_score=float(draft.get("retrieval_score", 0.0)),
            )
        )

    db.flush()
    vector_service.index_question(q.id, subject_id, q.question_text)
    return q