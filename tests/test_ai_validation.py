import pytest
from pydantic import ValidationError
from src.services.ai_service import QuestionBatchResponse, VerificationResponse


def test_mcq_validation_rejects_invalid_option_count():
    with pytest.raises(ValidationError):
        QuestionBatchResponse.model_validate(
            {
                "questions": [
                    {
                        "question_text": "What is gradient descent?",
                        "question_type": "MCQ",
                        "difficulty": "Easy",
                        "bloom_level": "Remember",
                        "reference_answer": "An optimization algorithm",
                        "options": [{"label": "A", "text": "Only one", "is_correct": True}],
                    }
                ]
            }
        )


def test_verification_schema_accepts_valid_payload():
    res = VerificationResponse.model_validate(
        {
            "verification_status": "Verified",
            "confidence": 0.92,
            "supporting_quote": "gradient descent minimizes loss",
            "reasoning": "Directly found in passage.",
        }
    )
    assert res.verification_status == "Verified"