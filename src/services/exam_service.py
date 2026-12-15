from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from src.database.models import Examination, ExaminationQuestion, Question, Topic


def analyze_syllabus_coverage(
    db: Session, subject_id: int, selected_questions: List[Dict]
) -> Dict:
    all_topics = (
        db.query(Topic)
        .filter(Topic.subject_id == subject_id)
        .order_by(Topic.unit_number, Topic.id)
        .all()
    )

    topic_marks: Dict[int, int] = defaultdict(int)
    topic_q_count: Dict[int, int] = defaultdict(int)
    diff_marks: Dict[str, int] = {"Easy": 0, "Medium": 0, "Hard": 0}
    diff_counts: Dict[str, int] = {"Easy": 0, "Medium": 0, "Hard": 0}
    total_exam_marks = 0

    for item in selected_questions:
        q: Question = item["question"]
        m = int(item["marks"])
        total_exam_marks += m
        if q.topic_id:
            topic_marks[q.topic_id] += m
            topic_q_count[q.topic_id] += 1
        if q.difficulty in diff_marks:
            diff_marks[q.difficulty] += m
            diff_counts[q.difficulty] += 1

    unit_map: Dict[str, Dict] = {}
    covered_topic_ids = set()
    missing_topics: List[Topic] = []

    for t in all_topics:
        ukey = f"Unit {t.unit_number}: {t.unit_title}"
        if ukey not in unit_map:
            unit_map[ukey] = {
                "unit_number": t.unit_number,
                "unit_title": t.unit_title,
                "total_topics": 0,
                "covered_topics": 0,
                "marks": 0,
                "questions": 0,
                "missing_topic_names": [],
            }
        unit_map[ukey]["total_topics"] += 1
        if topic_q_count.get(t.id, 0) > 0:
            unit_map[ukey]["covered_topics"] += 1
            unit_map[ukey]["marks"] += topic_marks[t.id]
            unit_map[ukey]["questions"] += topic_q_count[t.id]
            covered_topic_ids.add(t.id)
        else:
            missing_topics.append(t)
            unit_map[ukey]["missing_topic_names"].append(t.topic_name)

    unit_breakdown = []
    for ukey, data in sorted(unit_map.items(), key=lambda x: x[1]["unit_number"]):
        cov_pct = (
            round(data["covered_topics"] / data["total_topics"] * 100, 1)
            if data["total_topics"] > 0
            else 0.0
        )
        unit_breakdown.append({**data, "unit_label": ukey, "coverage_pct": cov_pct})

    total_topics = len(all_topics)
    overall_coverage_pct = (
        round(len(covered_topic_ids) / total_topics * 100, 1) if total_topics > 0 else 0.0
    )

    actual_diff_pct = {
        lvl: round((diff_marks[lvl] / total_exam_marks) * 100, 1) if total_exam_marks > 0 else 0.0
        for lvl in ("Easy", "Medium", "Hard")
    }

    missing_ids = [t.id for t in missing_topics]
    selected_q_ids = {item["question"].id for item in selected_questions}
    recommended_questions = []
    if missing_ids:
        candidates = (
            db.query(Question)
            .filter(
                Question.subject_id == subject_id,
                Question.status == "Approved",
                Question.topic_id.in_(missing_ids),
            )
            .all()
        )
        recommended_questions = [c for c in candidates if c.id not in selected_q_ids]

    return {
        "total_topics": total_topics,
        "covered_topics": len(covered_topic_ids),
        "overall_coverage_pct": overall_coverage_pct,
        "total_exam_marks": total_exam_marks,
        "unit_breakdown": unit_breakdown,
        "missing_topics": missing_topics,
        "missing_topics_data": [
            {"id": t.id, "unit_number": t.unit_number, "unit_title": t.unit_title, "topic_name": t.topic_name}
            for t in missing_topics
        ],
        "difficulty_marks": diff_marks,
        "difficulty_counts": diff_counts,
        "actual_difficulty_pct": actual_diff_pct,
        "recommended_questions": recommended_questions,
        "recommended_questions_data": [
            {"id": q.id, "difficulty": q.difficulty, "marks": q.marks, "question_text": q.question_text}
            for q in recommended_questions
        ],
    }


def evaluate_difficulty_balance(
    actual_pct: Dict[str, float], target_pct: Dict[str, float], tolerance: float = 10.0
) -> Dict:
    deviations = {}
    deficits = []
    for lvl in ("Easy", "Medium", "Hard"):
        diff = round(actual_pct.get(lvl, 0.0) - float(target_pct.get(lvl, 0.0)), 1)
        deviations[lvl] = diff
        if diff < -tolerance:
            deficits.append(f"Underrepresented {lvl} by {abs(diff):.1f}%")
        elif diff > tolerance:
            deficits.append(f"Overrepresented {lvl} by {diff:.1f}%")

    return {
        "is_balanced": len(deficits) == 0 and sum(actual_pct.values()) > 0,
        "deviations": deviations,
        "notes": deficits if deficits else ["Difficulty distribution matches target within ±10%."],
    }


def auto_select_balanced_questions(
    db: Session,
    subject_id: int,
    total_marks: int,
    difficulty_target: Dict[str, int],
    allowed_types: List[str],
    topic_ids: Optional[List[int]] = None,
    include_pending: bool = False,
) -> Dict:
    query = db.query(Question).filter(
        Question.subject_id == subject_id,
        Question.is_practice.is_(False),
    )
    if not include_pending:
        query = query.filter(Question.status == "Approved")
    if allowed_types:
        query = query.filter(Question.question_type.in_(allowed_types))
    if topic_ids:
        query = query.filter(Question.topic_id.in_(topic_ids))

    pool = query.all()
    selected: List[Question] = []
    used_ids = set()
    covered_topics = set()
    remaining_total = total_marks

    for lvl in ("Easy", "Medium", "Hard"):
        target_lvl_marks = round(total_marks * (float(difficulty_target.get(lvl, 0)) / 100.0))
        lvl_pool = [q for q in pool if q.difficulty == lvl and q.id not in used_ids]
        lvl_pool.sort(key=lambda q: (q.topic_id in covered_topics, -q.marks))

        acc = 0
        for q in lvl_pool:
            if acc >= target_lvl_marks or remaining_total <= 0:
                break
            if q.marks <= remaining_total and (acc + q.marks <= target_lvl_marks + 2):
                selected.append(q)
                used_ids.add(q.id)
                if q.topic_id:
                    covered_topics.add(q.topic_id)
                acc += q.marks
                remaining_total -= q.marks

    if remaining_total > 0:
        leftover = [q for q in pool if q.id not in used_ids]
        leftover.sort(key=lambda q: (q.topic_id in covered_topics, -q.marks))
        for q in leftover:
            if q.marks <= remaining_total:
                selected.append(q)
                used_ids.add(q.id)
                if q.topic_id:
                    covered_topics.add(q.topic_id)
                remaining_total -= q.marks
            if remaining_total == 0:
                break

    assigned_marks = sum(q.marks for q in selected)
    warnings = []
    if assigned_marks < total_marks:
        warnings.append(
            f"Question bank only supplied {assigned_marks}/{total_marks} marks matching your filters. "
            f"Shortfall: {total_marks - assigned_marks} marks."
        )

    return {
        "selected_questions": selected,
        "assigned_marks": assigned_marks,
        "shortfall_marks": max(0, total_marks - assigned_marks),
        "warnings": warnings,
    }


def create_examination(
    db: Session,
    title: str,
    subject_id: int,
    created_by: int,
    institution_name: str,
    instructions: str,
    duration_minutes: int,
    difficulty_target: Dict[str, int],
    selected_questions: List[Dict],
    publish_now: bool = False,
) -> Examination:
    total_marks = sum(int(item["marks"]) for item in selected_questions)
    exam = Examination(
        title=title.strip(),
        subject_id=subject_id,
        created_by=created_by,
        institution_name=institution_name.strip() or "ExamCraft Institute",
        instructions=instructions.strip(),
        total_marks=total_marks,
        duration_minutes=int(duration_minutes),
        difficulty_target=difficulty_target,
        status="Published" if publish_now else "Draft",
        published_at=datetime.utcnow() if publish_now else None,
    )
    db.add(exam)
    db.flush()

    section_map = {
        "MCQ": "Section A: Multiple Choice Questions",
        "Short Answer": "Section B: Short Answer Questions",
        "Long Answer": "Section C: Long Answer Questions",
        "Application": "Section D: Application-Based Questions",
    }

    sorted_items = sorted(
        selected_questions,
        key=lambda x: list(section_map.keys()).index(x["question"].question_type)
        if x["question"].question_type in section_map
        else 99,
    )

    for idx, item in enumerate(sorted_items, start=1):
        q: Question = item["question"]
        db.add(
            ExaminationQuestion(
                examination_id=exam.id,
                question_id=q.id,
                section_name=section_map.get(q.question_type, "Section A"),
                question_order=idx,
                marks=int(item["marks"]),
            )
        )
    db.flush()
    return exam