from src.database.models import Question, Subject, User
from src.services.similarity_service import check_duplicate_question


def test_duplicate_detection_flags_similar_question(db_session):
    user = User(full_name="Edu", email="e@e.com", password_hash="x", role="educator")
    db_session.add(user)
    db_session.flush()
    subj = Subject(name="ML", created_by=user.id)
    db_session.add(subj)
    db_session.flush()

    q = Question(
        subject_id=subj.id,
        created_by=user.id,
        question_text="Explain how L1 and L2 regularization prevent overfitting in linear models.",
        question_type="Short Answer",
        difficulty="Medium",
        bloom_level="Understand",
        marks=5,
        reference_answer="L1 and L2 add penalty terms.",
    )
    db_session.add(q)
    db_session.flush()

    res = check_duplicate_question(
        db_session,
        subj.id,
        "Explain how L1 and L2 regularization prevent overfitting in linear models?",
    )
    assert res["is_duplicate_warning"] is True
    assert res["similarity_score"] >= 0.9