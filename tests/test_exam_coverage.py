from src.database.models import Question, Subject, Topic, User
from src.services.exam_service import analyze_syllabus_coverage, evaluate_difficulty_balance


def test_coverage_and_difficulty_balance(db_session):
    user = User(full_name="Edu", email="e2@e.com", password_hash="x", role="educator")
    db_session.add(user)
    db_session.flush()
    subj = Subject(name="AI", created_by=user.id)
    db_session.add(subj)
    db_session.flush()

    t1 = Topic(subject_id=subj.id, unit_number=1, unit_title="Search", topic_name="BFS")
    t2 = Topic(subject_id=subj.id, unit_number=2, unit_title="Logic", topic_name="Resolution")
    db_session.add_all([t1, t2])
    db_session.flush()

    q1 = Question(
        subject_id=subj.id, topic_id=t1.id, created_by=user.id,
        question_text="Define BFS.", question_type="Short Answer",
        difficulty="Easy", bloom_level="Remember", marks=5, reference_answer="Level-order search",
    )
    db_session.add(q1)
    db_session.flush()

    cov = analyze_syllabus_coverage(db_session, subj.id, [{"question": q1, "marks": 5}])
    assert cov["overall_coverage_pct"] == 50.0
    assert len(cov["missing_topics"]) == 1 and cov["missing_topics"][0].topic_name == "Resolution"

    bal = evaluate_difficulty_balance(cov["actual_difficulty_pct"], {"Easy": 30, "Medium": 40, "Hard": 30})
    assert bal["is_balanced"] is False

### `tests/test_evaluation_analytics.py`
from datetime import datetime
from src.database.models import (
    Examination, ExaminationQuestion, Question, QuestionOption,
    StudentAnswer, Subject, Submission, Topic, User,
)
from src.services.analytics_service import get_student_performance_summary
from src.services.evaluation_service import release_exam_results
from src.services.vector_service import VectorService


def test_mcq_grading_release_and_recommendations(db_session, tmp_path):
    edu = User(full_name="Edu", email="ed@u.edu", password_hash="x", role="educator")
    stu = User(full_name="Stu", email="st@u.edu", password_hash="x", role="student")
    db_session.add_all([edu, stu])
    db_session.flush()

    subj = Subject(name="DBMS", created_by=edu.id)
    db_session.add(subj)
    db_session.flush()

    t1 = Topic(subject_id=subj.id, unit_number=1, unit_title="SQL", topic_name="Normalization")
    db_session.add(t1)
    db_session.flush()

    q = Question(
        subject_id=subj.id, topic_id=t1.id, created_by=edu.id,
        question_text="Which normal form removes transitive dependency?",
        question_type="MCQ", difficulty="Easy", bloom_level="Remember", marks=2,
        reference_answer="3NF", status="Approved",
    )
    db_session.add(q)
    db_session.flush()

    opt_wrong = QuestionOption(question_id=q.id, option_label="A", option_text="1NF", is_correct=False)
    opt_right = QuestionOption(question_id=q.id, option_label="B", option_text="3NF", is_correct=True)
    db_session.add_all([opt_wrong, opt_right])
    db_session.flush()

    exam = Examination(
        title="DBMS Quiz", subject_id=subj.id, created_by=edu.id, total_marks=2, duration_minutes=15, status="Published"
    )
    db_session.add(exam)
    db_session.flush()
    db_session.add(ExaminationQuestion(examination_id=exam.id, question_id=q.id, question_order=1, marks=2))

    sub = Submission(
        examination_id=exam.id, student_id=stu.id, started_at=datetime.utcnow(),
        submitted_at=datetime.utcnow(), status="Submitted", max_score=2,
    )
    db_session.add(sub)
    db_session.flush()
    db_session.add(StudentAnswer(submission_id=sub.id, question_id=q.id, selected_option_id=opt_wrong.id))
    db_session.flush()

    vec = VectorService(persist_dir=str(tmp_path / "chroma"))
    released = release_exam_results(db_session, exam, vec)
    assert released == 1
    assert sub.total_score == 0.0

    summary = get_student_performance_summary(db_session, stu.id)
    assert summary["completed_exams"] == 1
    assert len(summary["weak_topics"]) == 1
