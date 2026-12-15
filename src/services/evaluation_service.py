from collections import defaultdict
from datetime import datetime
from typing import List, Tuple
from sqlalchemy.orm import Session
from src.database.models import (
    EvaluationResult,
    Examination,
    ExaminationQuestion,
    PerformanceRecord,
    QuestionOption,
    Submission,
)
from src.services import ai_service, analytics_service
from src.services.vector_service import VectorService


def grade_mcqs_for_submission(db: Session, submission: Submission) -> None:
    eq_map = {
        eq.question_id: eq.marks
        for eq in db.query(ExaminationQuestion)
        .filter(ExaminationQuestion.examination_id == submission.examination_id)
        .all()
    }
    for ans in submission.answers:
        q = ans.question
        if q.question_type != "MCQ":
            continue
        max_marks = float(eq_map.get(q.id, q.marks))
        is_correct = False
        if ans.selected_option_id:
            opt = db.query(QuestionOption).filter(QuestionOption.id == ans.selected_option_id).first()
            is_correct = bool(opt and opt.is_correct)
        marks = max_marks if is_correct else 0.0
        fb = "Correct option selected." if is_correct else f"Incorrect. Reference answer: {q.reference_answer}"

        if not ans.evaluation:
            db.add(
                EvaluationResult(
                    student_answer_id=ans.id,
                    ai_suggested_marks=marks,
                    final_marks=marks,
                    max_marks=max_marks,
                    ai_feedback=fb,
                    educator_feedback="",
                    missing_concepts=[],
                    incorrect_points=[] if is_correct else ["Incorrect option chosen"],
                    is_reviewed=True,
                )
            )
    db.flush()


def run_ai_evaluation_for_submission(db: Session, submission: Submission) -> Tuple[int, List[str]]:
    grade_mcqs_for_submission(db, submission)
    eq_map = {
        eq.question_id: eq.marks
        for eq in db.query(ExaminationQuestion)
        .filter(ExaminationQuestion.examination_id == submission.examination_id)
        .all()
    }
    evaluated_count = 0
    errors: List[str] = []

    for ans in submission.answers:
        q = ans.question
        if q.question_type == "MCQ":
            continue
        max_marks = float(eq_map.get(q.id, q.marks))
        try:
            ai_res = ai_service.evaluate_descriptive_answer(
                question_text=q.question_text,
                reference_answer=q.reference_answer,
                marking_rubric=q.marking_rubric,
                max_marks=max_marks,
                student_answer=ans.answer_text or "",
            )
            ev = ans.evaluation
            if ev:
                ev.ai_suggested_marks = ai_res.suggested_marks
                if not ev.is_reviewed:
                    ev.final_marks = ai_res.suggested_marks
                ev.ai_feedback = ai_res.feedback
                ev.missing_concepts = ai_res.missing_concepts
                ev.incorrect_points = ai_res.incorrect_points
                ev.evaluated_at = datetime.utcnow()
            else:
                db.add(
                    EvaluationResult(
                        student_answer_id=ans.id,
                        ai_suggested_marks=ai_res.suggested_marks,
                        final_marks=ai_res.suggested_marks,
                        max_marks=max_marks,
                        ai_feedback=ai_res.feedback,
                        missing_concepts=ai_res.missing_concepts,
                        incorrect_points=ai_res.incorrect_points,
                        is_reviewed=False,
                    )
                )
            evaluated_count += 1
        except ai_service.AIServiceError as exc:
            errors.append(f"Question {q.id}: {exc}")

    recompute_submission_totals(db, submission)
    if submission.status == "Submitted":
        submission.status = "Evaluated"
    db.flush()
    return evaluated_count, errors


def recompute_submission_totals(db: Session, submission: Submission) -> None:
    total_score = 0.0
    max_score = float(submission.examination.total_marks) if submission.examination else 0.0
    for ans in submission.answers:
        if ans.evaluation:
            total_score += float(ans.evaluation.final_marks)
    submission.total_score = round(total_score, 2)
    submission.max_score = round(max_score, 2)
    submission.percentage = round((total_score / max_score) * 100, 2) if max_score > 0 else 0.0
    db.flush()


def update_educator_review(
    db: Session,
    evaluation_id: int,
    educator_id: int,
    final_marks: float,
    educator_feedback: str,
) -> EvaluationResult:
    ev = db.query(EvaluationResult).filter(EvaluationResult.id == evaluation_id).first()
    if not ev:
        raise ValueError("Evaluation record not found.")
    ev.final_marks = round(max(0.0, min(float(ev.max_marks), float(final_marks))), 2)
    ev.educator_feedback = educator_feedback.strip()
    ev.is_reviewed = True
    ev.reviewed_by = educator_id
    ev.reviewed_at = datetime.utcnow()
    db.flush()
    recompute_submission_totals(db, ev.student_answer.submission)
    return ev


def release_exam_results(
    db: Session, examination: Examination, vector_service: VectorService
) -> int:
    submissions = (
        db.query(Submission)
        .filter(
            Submission.examination_id == examination.id,
            Submission.status.in_(["Submitted", "Evaluated", "Released"]),
        )
        .all()
    )
    released = 0
    for sub in submissions:
        grade_mcqs_for_submission(db, sub)
        recompute_submission_totals(db, sub)
        sub.status = "Released"
        _record_performance_and_recommendations(db, sub, vector_service)
        released += 1

    examination.results_released = True
    db.flush()
    return released


def _record_performance_and_recommendations(
    db: Session, submission: Submission, vector_service: VectorService
) -> None:
    db.query(PerformanceRecord).filter(PerformanceRecord.submission_id == submission.id).delete()

    topic_diff_buckets = defaultdict(lambda: {"got": 0.0, "max": 0.0})
    for ans in submission.answers:
        q = ans.question
        ev = ans.evaluation
        got = float(ev.final_marks) if ev else 0.0
        mx = float(ev.max_marks) if ev else float(q.marks)
        topic_diff_buckets[(q.topic_id, q.difficulty)]["got"] += got
        topic_diff_buckets[(q.topic_id, q.difficulty)]["max"] += mx

    for (topic_id, diff), stats in topic_diff_buckets.items():
        pct = round((stats["got"] / stats["max"]) * 100, 2) if stats["max"] > 0 else 0.0
        db.add(
            PerformanceRecord(
                student_id=submission.student_id,
                submission_id=submission.id,
                subject_id=submission.examination.subject_id,
                topic_id=topic_id,
                difficulty=diff,
                marks_obtained=stats["got"],
                max_marks=stats["max"],
                percentage=pct,
            )
        )
    db.flush()
    analytics_service.refresh_student_recommendations(
        db=db,
        student_id=submission.student_id,
        subject_id=submission.examination.subject_id,
        vector_service=vector_service,
    )