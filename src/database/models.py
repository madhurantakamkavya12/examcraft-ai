from datetime import datetime
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from src.database.connection import Base

JSONType = JSON().with_variant(JSONB, "postgresql")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False)
    institution = Column(String(200), default="ExamCraft Institute")
    created_at = Column(DateTime, default=datetime.utcnow)


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    code = Column(String(50), default="")
    description = Column(Text, default="")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime, default=datetime.utcnow)

    documents = relationship("Document", back_populates="subject", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="subject", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(20), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    page_count = Column(Integer, default=1)
    raw_text = Column(Text, nullable=False)
    chunk_count = Column(Integer, default=0)
    status = Column(String(30), default="Processed")
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    subject = relationship("Subject", back_populates="documents")
    topics = relationship("Topic", back_populates="document")


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    unit_number = Column(Integer, default=1)
    unit_title = Column(String(255), nullable=False)
    topic_name = Column(String(255), nullable=False)
    subtopics = Column(JSONType, default=list)
    keywords = Column(JSONType, default=list)
    importance_weight = Column(Float, default=1.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    subject = relationship("Subject", back_populates="topics")
    document = relationship("Document", back_populates="topics")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    question_text = Column(Text, nullable=False)
    question_type = Column(String(30), nullable=False)
    difficulty = Column(String(20), nullable=False)
    bloom_level = Column(String(20), nullable=False)
    marks = Column(Integer, nullable=False, default=2)
    reference_answer = Column(Text, nullable=False)
    explanation = Column(Text, default="")
    marking_rubric = Column(Text, default="")
    status = Column(String(20), nullable=False, default="Pending")
    verification_status = Column(String(40), nullable=False, default="Needs Review")
    verification_notes = Column(Text, default="")
    similarity_score = Column(Float, default=0.0)
    similar_question_id = Column(Integer, ForeignKey("questions.id", ondelete="SET NULL"), nullable=True)
    is_practice = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    options = relationship("QuestionOption", back_populates="question", cascade="all, delete-orphan")
    sources = relationship("QuestionSource", back_populates="question", cascade="all, delete-orphan")
    topic = relationship("Topic")


class QuestionOption(Base):
    __tablename__ = "question_options"

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    option_label = Column(String(5), nullable=False)
    option_text = Column(Text, nullable=False)
    is_correct = Column(Boolean, nullable=False, default=False)

    question = relationship("Question", back_populates="options")


class QuestionSource(Base):
    __tablename__ = "question_sources"

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    chunk_id = Column(String(120))
    source_passage = Column(Text, nullable=False)
    retrieval_score = Column(Float, default=0.0)

    question = relationship("Question", back_populates="sources")


class Examination(Base):
    __tablename__ = "examinations"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    institution_name = Column(String(255), default="ExamCraft Institute")
    instructions = Column(Text, default="Answer all questions carefully.")
    total_marks = Column(Integer, nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    difficulty_target = Column(JSONType, default=lambda: {"Easy": 30, "Medium": 40, "Hard": 30})
    status = Column(String(20), nullable=False, default="Draft")
    results_released = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    published_at = Column(DateTime, nullable=True)

    exam_questions = relationship(
        "ExaminationQuestion", back_populates="examination", cascade="all, delete-orphan"
    )
    subject = relationship("Subject")


class ExaminationQuestion(Base):
    __tablename__ = "examination_questions"
    __table_args__ = (UniqueConstraint("examination_id", "question_id", name="uq_exam_question"),)

    id = Column(Integer, primary_key=True, index=True)
    examination_id = Column(Integer, ForeignKey("examinations.id", ondelete="CASCADE"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    section_name = Column(String(100), default="Section A")
    question_order = Column(Integer, nullable=False)
    marks = Column(Integer, nullable=False)

    examination = relationship("Examination", back_populates="exam_questions")
    question = relationship("Question")


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (UniqueConstraint("examination_id", "student_id", name="uq_exam_student"),)

    id = Column(Integer, primary_key=True, index=True)
    examination_id = Column(Integer, ForeignKey("examinations.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    submitted_at = Column(DateTime, nullable=True)
    status = Column(String(20), nullable=False, default="In Progress")
    total_score = Column(Float, default=0.0)
    max_score = Column(Float, default=0.0)
    percentage = Column(Float, default=0.0)
    time_taken_seconds = Column(Integer, default=0)

    answers = relationship("StudentAnswer", back_populates="submission", cascade="all, delete-orphan")
    examination = relationship("Examination")
    student = relationship("User")


class StudentAnswer(Base):
    __tablename__ = "student_answers"
    __table_args__ = (UniqueConstraint("submission_id", "question_id", name="uq_sub_question"),)

    id = Column(Integer, primary_key=True, index=True)
    submission_id = Column(Integer, ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    selected_option_id = Column(Integer, ForeignKey("question_options.id", ondelete="SET NULL"), nullable=True)
    answer_text = Column(Text, default="")
    saved_at = Column(DateTime, default=datetime.utcnow)

    submission = relationship("Submission", back_populates="answers")
    question = relationship("Question")
    evaluation = relationship("EvaluationResult", back_populates="student_answer", uselist=False, cascade="all, delete-orphan")


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id = Column(Integer, primary_key=True, index=True)
    student_answer_id = Column(Integer, ForeignKey("student_answers.id", ondelete="CASCADE"), unique=True, nullable=False)
    ai_suggested_marks = Column(Float, default=0.0)
    final_marks = Column(Float, default=0.0)
    max_marks = Column(Float, nullable=False)
    ai_feedback = Column(Text, default="")
    educator_feedback = Column(Text, default="")
    missing_concepts = Column(JSONType, default=list)
    incorrect_points = Column(JSONType, default=list)
    is_reviewed = Column(Boolean, nullable=False, default=False)
    reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    evaluated_at = Column(DateTime, default=datetime.utcnow)
    reviewed_at = Column(DateTime, nullable=True)

    student_answer = relationship("StudentAnswer", back_populates="evaluation")


class PerformanceRecord(Base):
    __tablename__ = "performance_records"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    submission_id = Column(Integer, ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    difficulty = Column(String(20))
    marks_obtained = Column(Float, nullable=False)
    max_marks = Column(Float, nullable=False)
    percentage = Column(Float, nullable=False)
    recorded_at = Column(DateTime, default=datetime.utcnow)


class LearningRecommendation(Base):
    __tablename__ = "learning_recommendations"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    weakness_score = Column(Float, nullable=False)
    recommended_difficulty = Column(String(20), nullable=False)
    reason = Column(Text, nullable=False)
    suggested_passage = Column(Text, default="")
    status = Column(String(20), nullable=False, default="Active")
    created_at = Column(DateTime, default=datetime.utcnow)

    topic = relationship("Topic")