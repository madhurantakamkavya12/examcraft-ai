import json
import time
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, ValidationError, field_validator
from src.config import settings


class AIServiceError(Exception):
    """Raised when Gemini API is unconfigured, unreachable, or returns invalid output."""


# ---------- Pydantic Schemas for Strict AI Output Validation ----------

class ExtractedTopicItem(BaseModel):
    unit_number: int = Field(ge=1, le=50)
    unit_title: str = Field(min_length=2)
    topic_name: str = Field(min_length=2)
    subtopics: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    importance_weight: float = Field(default=1.0, ge=0.2, le=5.0)


class SyllabusExtractionResponse(BaseModel):
    topics: List[ExtractedTopicItem] = Field(min_length=1)


class MCQOptionItem(BaseModel):
    label: Literal["A", "B", "C", "D"]
    text: str = Field(min_length=1)
    is_correct: bool


class GeneratedQuestionItem(BaseModel):
    question_text: str = Field(min_length=8)
    question_type: Literal["MCQ", "Short Answer", "Long Answer", "Application"]
    difficulty: Literal["Easy", "Medium", "Hard"]
    bloom_level: Literal["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
    reference_answer: str = Field(min_length=1)
    explanation: str = Field(default="")
    marking_rubric: str = Field(default="")
    source_quote: str = Field(default="")
    options: List[MCQOptionItem] = Field(default_factory=list)

    @field_validator("options")
    @classmethod
    def validate_mcq_options(cls, v, info):
        qtype = info.data.get("question_type")
        if qtype == "MCQ":
            if len(v) != 4:
                raise ValueError("MCQ must have exactly 4 options (A, B, C, D).")
            if sum(1 for o in v if o.is_correct) != 1:
                raise ValueError("MCQ must have exactly 1 correct option.")
        return v


class QuestionBatchResponse(BaseModel):
    questions: List[GeneratedQuestionItem] = Field(min_length=1)


class VerificationResponse(BaseModel):
    verification_status: Literal["Verified", "Needs Review", "Insufficient Source Evidence"]
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_quote: str = Field(default="")
    reasoning: str = Field(min_length=3)


class AnswerEvaluationResponse(BaseModel):
    suggested_marks: float = Field(ge=0.0)
    feedback: str = Field(min_length=3)
    missing_concepts: List[str] = Field(default_factory=list)
    incorrect_points: List[str] = Field(default_factory=list)


# ---------- Gemini Client & Resilient JSON Generation ----------

def _get_gemini_client():
    if not settings.gemini_api_key or settings.gemini_api_key == "your_gemini_api_key_here":
        raise AIServiceError(
            "GEMINI_API_KEY is not configured. Please add a valid Gemini API key to your .env file."
        )
    try:
        from google import genai
        return genai.Client(api_key=settings.gemini_api_key)
    except Exception as exc:
        raise AIServiceError(f"Failed to initialize Gemini client: {exc}") from exc


def _discover_fallback_models(client, failed_model: str) -> List[str]:
    candidates: List[str] = []
    excluded_terms = ("embedding", "tts", "image", "imagen", "veo", "aqa", "robotics")
    try:
        discovered = []
        for m in client.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "")
            actions = getattr(m, "supported_actions", []) or []
            if "gemini" in name and not any(t in name for t in excluded_terms):
                if not actions or "generateContent" in actions:
                    discovered.append(name)
        flash_models = [n for n in discovered if "flash" in n]
        other_models = [n for n in discovered if "flash" not in n]
        candidates.extend(flash_models + other_models)
    except Exception:
        candidates.extend(
            ["gemini-3.8-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash", "gemini-2.5-flash"]
        )

    seen = {failed_model}
    unique_candidates = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            unique_candidates.append(c)
    return unique_candidates[:6]


def _call_gemini_json(prompt: str, schema_cls: type[BaseModel], max_retries: int = 2) -> Any:
    client = _get_gemini_client()
    from google.genai import types

    models_to_try = [settings.gemini_model]
    discovered_fallbacks = False
    last_error: Optional[Exception] = None

    idx = 0
    while idx < len(models_to_try):
        model_name = models_to_try[idx]
        for attempt in range(1, max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.25,
                    ),
                )
                raw_text = (response.text or "").strip()
                if raw_text.startswith("```"):
                    raw_text = raw_text.strip("`")
                    if raw_text.startswith("json"):
                        raw_text = raw_text[4:].strip()
                parsed = json.loads(raw_text)
                return schema_cls.model_validate(parsed)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                prompt = (
                    f"{prompt}\n\nPrevious response failed JSON schema validation ({exc}). "
                    "Return ONLY valid JSON matching the exact requested schema."
                )
            except Exception as exc:
                last_error = exc
                err_str = str(exc)
                if "404" in err_str or "NOT_FOUND" in err_str:
                    if not discovered_fallbacks:
                        discovered_fallbacks = True
                        models_to_try.extend(_discover_fallback_models(client, model_name))
                    break
                if any(code in err_str for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
                    if attempt == max_retries:
                        if not discovered_fallbacks:
                            discovered_fallbacks = True
                            models_to_try.extend(_discover_fallback_models(client, model_name))
                        break
                    time.sleep(2.0 * attempt)
                elif attempt < max_retries:
                    time.sleep(1.5 * attempt)
        idx += 1

    raise AIServiceError(f"Gemini API call failed: {last_error}")


# ---------- Core AI Capabilities ----------

def extract_syllabus_from_text(document_text: str, subject_name: str) -> SyllabusExtractionResponse:
    excerpt = document_text[:18000]
    prompt = f"""
You are an expert academic curriculum analyst.
Analyze the following academic material for the subject "{subject_name}" and extract a structured syllabus.
Do NOT invent topics outside the provided text.

Return strict JSON:
{{
  "topics": [
    {{
      "unit_number": 1,
      "unit_title": "Unit Title",
      "topic_name": "Specific Topic Name",
      "subtopics": ["subtopic 1", "subtopic 2"],
      "keywords": ["keyword1", "keyword2"],
      "importance_weight": 1.0
    }}
  ]
}}

Academic Material:
\"\"\"
{excerpt}
\"\"\"
"""
    return _call_gemini_json(prompt, SyllabusExtractionResponse)


def generate_questions_with_rag(
    context_passages: List[str],
    subject_name: str,
    unit_title: str,
    topic_name: str,
    question_type: str,
    difficulty: str,
    num_questions: int,
    marks: int,
) -> QuestionBatchResponse:
    context_block = "\n\n---\n\n".join(context_passages[:6])
    mcq_rule = (
        'For "MCQ", include an "options" array of 4 items (labels A, B, C, D) with exactly one "is_correct": true.'
        if question_type == "MCQ"
        else 'For non-MCQ questions, "options" must be an empty list [].'
    )
    prompt = f"""
You are an expert university examiner. Generate {num_questions} {difficulty}-difficulty {question_type} question(s)
for Subject: "{subject_name}", Unit: "{unit_title}", Topic: "{topic_name}", Marks: {marks}.

RULES:
1. Base EVERY question, answer, and explanation strictly on the Source Passages below.
2. Classify each question into the most accurate Bloom's Taxonomy level: Remember, Understand, Apply, Analyze, Evaluate, or Create.
3. {mcq_rule}
4. Provide a clear "marking_rubric" and "source_quote" from the Source Passages.

Return strict JSON:
{{
  "questions": [
    {{
      "question_text": "...",
      "question_type": "{question_type}",
      "difficulty": "{difficulty}",
      "bloom_level": "Understand",
      "reference_answer": "...",
      "explanation": "...",
      "marking_rubric": "...",
      "source_quote": "...",
      "options": []
    }}
  ]
}}

Source Passages:
\"\"\"
{context_block}
\"\"\"
"""
    return _call_gemini_json(prompt, QuestionBatchResponse)


def verify_question_against_sources(
    question_text: str, reference_answer: str, retrieved_passages: List[Dict]
) -> VerificationResponse:
    if not retrieved_passages:
        return VerificationResponse(
            verification_status="Insufficient Source Evidence",
            confidence=0.0,
            supporting_quote="",
            reasoning="No matching source passages were retrieved from the uploaded documents.",
        )

    passages_text = "\n\n".join(
        [f"[Score: {p.get('score', 0)}] {p.get('text', '')}" for p in retrieved_passages[:4]]
    )
    prompt = f"""
Verify whether the Question and Reference Answer are accurately supported by the Retrieved Source Passages.
- "Verified": Clearly supported by the passages.
- "Needs Review": Partially supported or ambiguous.
- "Insufficient Source Evidence": Not supported or contradicted.

Question: {question_text}
Reference Answer: {reference_answer}

Retrieved Source Passages:
\"\"\"
{passages_text}
\"\"\"

Return strict JSON:
{{
  "verification_status": "Verified | Needs Review | Insufficient Source Evidence",
  "confidence": 0.85,
  "supporting_quote": "...",
  "reasoning": "..."
}}
"""
    return _call_gemini_json(prompt, VerificationResponse)


def evaluate_descriptive_answer(
    question_text: str,
    reference_answer: str,
    marking_rubric: str,
    max_marks: float,
    student_answer: str,
) -> AnswerEvaluationResponse:
    if not student_answer or not student_answer.strip():
        return AnswerEvaluationResponse(
            suggested_marks=0.0,
            feedback="No answer was submitted by the student.",
            missing_concepts=["Complete answer missing"],
            incorrect_points=[],
        )

    prompt = f"""
Evaluate the student's descriptive answer fairly against the Reference Answer and Marking Rubric.
Award marks strictly between 0 and {max_marks}.

Question: {question_text}
Maximum Marks: {max_marks}
Reference Answer: {reference_answer}
Marking Rubric: {marking_rubric or "Award marks proportionally for accurate key concepts."}

Student Answer:
\"\"\"
{student_answer}
\"\"\"

Return strict JSON:
{{
  "suggested_marks": 0.0,
  "feedback": "...",
  "missing_concepts": ["concept 1"],
  "incorrect_points": ["point 1"]
}}
"""
    result = _call_gemini_json(prompt, AnswerEvaluationResponse)
    result.suggested_marks = round(max(0.0, min(float(max_marks), result.suggested_marks)), 2)
    return result