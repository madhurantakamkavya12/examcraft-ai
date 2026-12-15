"""Seed initial educator, student, sample subject, document, topics, and approved questions."""
from src.database.connection import get_db, init_db
from src.database.models import Question, QuestionOption, QuestionSource, Topic
from src.services.auth_service import register_user
from src.services.document_service import get_or_create_subject, save_uploaded_document
from src.services.vector_service import VectorService


SAMPLE_TEXT = """
Unit 1: Supervised Learning Foundations
Supervised learning trains models on labeled input-output pairs. Linear regression predicts continuous values by minimizing mean squared error (MSE). Logistic regression models binary class probabilities using the sigmoid function and optimizes cross-entropy loss.
Decision trees recursively partition feature space using impurity metrics such as Gini impurity and information gain (entropy). Overfitting in decision trees is controlled via pruning and maximum depth constraints.

Unit 2: Model Evaluation and Regularization
Cross-validation (such as k-fold cross-validation) estimates generalization performance on unseen data. Regularization techniques such as L1 (Lasso) and L2 (Ridge) penalize large weights to reduce variance and prevent overfitting.
Precision measures the fraction of predicted positives that are truly positive, while Recall measures the fraction of actual positives correctly identified.
"""


def run_seed() -> None:
    init_db()
    vector_svc = VectorService()

    with get_db() as db:
        _, _, edu = register_user(
            db, "Dr. Asha Verma", "educator@examcraft.ai", "Educator123!", "educator", "ExamCraft Institute"
        )
        _, _, stu = register_user(
            db, "Rohan Mehta", "student@examcraft.ai", "Student123!", "student", "ExamCraft Institute"
        )
        if not edu:
            from src.database.models import User
            edu = db.query(User).filter(User.email == "educator@examcraft.ai").first()

        subj = get_or_create_subject(db, "Machine Learning", "CS601", "Core ML Syllabus", edu.id)
        if not subj.documents:
            ok, _, doc = save_uploaded_document(
                db, subj.id, edu.id, "ml_notes.txt", SAMPLE_TEXT.encode("utf-8"), vector_svc
            )
            if ok and doc:
                t1 = Topic(
                    subject_id=subj.id, document_id=doc.id, unit_number=1,
                    unit_title="Supervised Learning Foundations", topic_name="Linear and Logistic Regression",
                    keywords=["MSE", "sigmoid", "cross-entropy"],
                )
                t2 = Topic(
                    subject_id=subj.id, document_id=doc.id, unit_number=1,
                    unit_title="Supervised Learning Foundations", topic_name="Decision Trees and Pruning",
                    keywords=["Gini", "entropy", "pruning"],
                )
                t3 = Topic(
                    subject_id=subj.id, document_id=doc.id, unit_number=2,
                    unit_title="Model Evaluation and Regularization", topic_name="Regularization and Metrics",
                    keywords=["L1", "L2", "precision", "recall"],
                )
                db.add_all([t1, t2, t3])
                db.flush()

                q1 = Question(
                    subject_id=subj.id, topic_id=t1.id, created_by=edu.id,
                    question_text="Which activation function does logistic regression use to model binary class probabilities?",
                    question_type="MCQ", difficulty="Easy", bloom_level="Remember", marks=2,
                    reference_answer="Sigmoid function", explanation="Logistic regression uses the sigmoid function.",
                    status="Approved", verification_status="Verified",
                    verification_notes="Directly supported by Unit 1 notes.",
                )
                db.add(q1)
                db.flush()
                db.add_all([
                    QuestionOption(question_id=q1.id, option_label="A", option_text="ReLU", is_correct=False),
                    QuestionOption(question_id=q1.id, option_label="B", option_text="Sigmoid", is_correct=True),
                    QuestionOption(question_id=q1.id, option_label="C", option_text="Softmax", is_correct=False),
                    QuestionOption(question_id=q1.id, option_label="D", option_text="Tanh", is_correct=False),
                ])
                db.add(QuestionSource(
                    question_id=q1.id, document_id=doc.id,
                    source_passage="Logistic regression models binary class probabilities using the sigmoid function.",
                    retrieval_score=0.95,
                ))

                q2 = Question(
                    subject_id=subj.id, topic_id=t3.id, created_by=edu.id,
                    question_text="Explain how L1 and L2 regularization prevent overfitting and distinguish Precision from Recall.",
                    question_type="Short Answer", difficulty="Medium", bloom_level="Understand", marks=5,
                    reference_answer="L1 (Lasso) and L2 (Ridge) add weight penalties to reduce variance. Precision is TP/(TP+FP); Recall is TP/(TP+FN).",
                    marking_rubric="2.5 marks for L1/L2 explanation, 2.5 marks for Precision vs Recall.",
                    status="Approved", verification_status="Verified",
                    verification_notes="Directly supported by Unit 2 notes.",
                )
                db.add(q2)
                db.flush()
                vector_svc.index_question(q1.id, subj.id, q1.question_text)
                vector_svc.index_question(q2.id, subj.id, q2.question_text)

    print("Seed completed. Educator: educator@examcraft.ai / Educator123! | Student: student@examcraft.ai / Student123!")


if __name__ == "__main__":
    run_seed()
