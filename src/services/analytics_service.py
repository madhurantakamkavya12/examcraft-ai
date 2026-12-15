from collections import defaultdict
from typing import Dict, List
from sqlalchemy.orm import Session
from src.database.models import (
    LearningRecommendation,
    PerformanceRecord,
    Submission,
    Topic,
)
from src.services.vector_service import VectorService


def get_student_performance_summary(db: Session, student_id: int) -> Dict:
    released_subs = (
        db.query(Submission)
        .filter(Submission.student_id == student_id, Submission.status == "Released")
        .order_by(Submission.submitted_at.asc())
        .all()
    )
    records = db.query(PerformanceRecord).filter(PerformanceRecord.student_id == student_id).all()

    history = [
        {
            "exam_title": s.examination.title if s.examination else f"Exam {s.examination_id}",
            "subject": s.examination.subject.name if s.examination and s.examination.subject else "N/A",
            "date": s.submitted_at.strftime("%Y-%m-%d %H:%M") if s.submitted_at else "N/A",
            "score": s.total_score,
            "max_score": s.max_score,
            "percentage": s.percentage,
        }
        for s in released_subs
    ]

    topic_agg = defaultdict(lambda: {"got": 0.0, "max": 0.0})
    diff_agg = defaultdict(lambda: {"got": 0.0, "max": 0.0})
    for r in records:
        if r.topic_id:
            topic_agg[r.topic_id]["got"] += r.marks_obtained
            topic_agg[r.topic_id]["max"] += r.max_marks
        if r.difficulty:
            diff_agg[r.difficulty]["got"] += r.marks_obtained
            diff_agg[r.difficulty]["max"] += r.max_marks

    topics_map = {t.id: t for t in db.query(Topic).all()}
    topic_scores = []
    unit_agg = defaultdict(lambda: {"got": 0.0, "max": 0.0})

    for tid, st in topic_agg.items():
        t = topics_map.get(tid)
        pct = round((st["got"] / st["max"]) * 100, 1) if st["max"] > 0 else 0.0
        tname = t.topic_name if t else f"Topic {tid}"
        uname = f"Unit {t.unit_number}: {t.unit_title}" if t else "General"
        topic_scores.append(
            {
                "topic_id": tid,
                "topic_name": tname,
                "unit_name": uname,
                "marks_obtained": st["got"],
                "max_marks": st["max"],
                "percentage": pct,
            }
        )
        unit_agg[uname]["got"] += st["got"]
        unit_agg[uname]["max"] += st["max"]

    unit_scores = [
        {
            "unit_name": uname,
            "marks_obtained": st["got"],
            "max_marks": st["max"],
            "percentage": round((st["got"] / st["max"]) * 100, 1) if st["max"] > 0 else 0.0,
        }
        for uname, st in unit_agg.items()
    ]

    difficulty_scores = [
        {
            "difficulty": d,
            "marks_obtained": st["got"],
            "max_marks": st["max"],
            "percentage": round((st["got"] / st["max"]) * 100, 1) if st["max"] > 0 else 0.0,
        }
        for d, st in diff_agg.items()
    ]

    strong_topics = sorted([t for t in topic_scores if t["percentage"] >= 75.0], key=lambda x: -x["percentage"])
    weak_topics = sorted([t for t in topic_scores if t["percentage"] < 60.0], key=lambda x: x["percentage"])

    avg_pct = round(sum(h["percentage"] for h in history) / len(history), 1) if history else 0.0
    improvement = (
        round(history[-1]["percentage"] - history[-2]["percentage"], 1) if len(history) >= 2 else 0.0
    )

    return {
        "completed_exams": len(released_subs),
        "average_percentage": avg_pct,
        "improvement_delta": improvement,
        "history": history,
        "topic_scores": topic_scores,
        "unit_scores": unit_scores,
        "difficulty_scores": difficulty_scores,
        "strong_topics": strong_topics,
        "weak_topics": weak_topics,
    }


def refresh_student_recommendations(
    db: Session,
    student_id: int,
    subject_id: int,
    vector_service: VectorService,
) -> List[LearningRecommendation]:
    """
    Generate data-driven revision recommendations strictly from recorded performance_records.
    Marks previously weak topics as 'Improved' if average score >= 70%.
    """
    records = (
        db.query(PerformanceRecord)
        .filter(
            PerformanceRecord.student_id == student_id,
            PerformanceRecord.subject_id == subject_id,
        )
        .all()
    )
    topic_stats = defaultdict(lambda: {"got": 0.0, "max": 0.0})
    for r in records:
        if r.topic_id:
            topic_stats[r.topic_id]["got"] += r.marks_obtained
            topic_stats[r.topic_id]["max"] += r.max_marks

    existing_recs = {
        rec.topic_id: rec
        for rec in db.query(LearningRecommendation)
        .filter(
            LearningRecommendation.student_id == student_id,
            LearningRecommendation.subject_id == subject_id,
        )
        .all()
    }

    updated: List[LearningRecommendation] = []
    for tid, st in topic_stats.items():
        pct = round((st["got"] / st["max"]) * 100, 1) if st["max"] > 0 else 0.0
        topic = db.query(Topic).filter(Topic.id == tid).first()
        if not topic:
            continue

        if pct >= 70.0:
            if tid in existing_recs and existing_recs[tid].status == "Active":
                existing_recs[tid].status = "Improved"
                existing_recs[tid].reason = f"Improved to {pct}% across assessments."
            continue

        # Topic needs revision (< 70%)
        if pct < 40.0:
            rec_diff = "Easy"
        elif pct < 60.0:
            rec_diff = "Medium"
        else:
            rec_diff = "Hard"

        chunks = vector_service.retrieve_relevant_chunks(
            query=f"{topic.unit_title} {topic.topic_name}",
            subject_id=subject_id,
            top_k=1,
            document_id=topic.document_id,
        )
        passage = chunks[0]["text"] if chunks else ""
        doc_id = chunks[0].get("document_id") if chunks else topic.document_id
        reason = (
            f"Recorded score in '{topic.topic_name}' is {pct}% ({st['got']}/{st['max']} marks). "
            f"Revise core concepts and practice {rec_diff}-level questions."
        )

        if tid in existing_recs:
            rec = existing_recs[tid]
            rec.weakness_score = round(100.0 - pct, 1)
            rec.recommended_difficulty = rec_diff
            rec.reason = reason
            rec.suggested_passage = passage or rec.suggested_passage
            rec.document_id = doc_id
            rec.status = "Active"
        else:
            rec = LearningRecommendation(
                student_id=student_id,
                subject_id=subject_id,
                topic_id=tid,
                document_id=doc_id,
                weakness_score=round(100.0 - pct, 1),
                recommended_difficulty=rec_diff,
                reason=reason,
                suggested_passage=passage,
                status="Active",
            )
            db.add(rec)
        updated.append(rec)

    db.flush()
    return updated