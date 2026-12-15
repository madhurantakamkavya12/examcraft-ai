"""
Evaluation harness for ExamCraft AI (Section 11 targets).
Supply a JSON ground-truth file rather than hardcoded/fabricated results.
"""
import json
import sys
from sklearn.metrics import f1_score, precision_score
from src.services.vector_service import VectorService, compute_text_similarity


def evaluate_bloom_f1(y_true: list[str], y_pred: list[str]) -> float:
    return round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4)


def evaluate_duplicate_precision(pairs: list[dict], threshold: float = 0.78) -> float:
    y_true = [int(p["is_duplicate"]) for p in pairs]
    y_pred = [
        1 if compute_text_similarity(p["q1"], p["q2"]) >= threshold else 0
        for p in pairs
    ]
    return round(float(precision_score(y_true, y_pred, zero_division=0)), 4)


def evaluate_retrieval_recall_at_5(queries: list[dict], subject_id: int) -> float:
    vs = VectorService()
    hits = 0
    for item in queries:
        results = vs.retrieve_relevant_chunks(item["query"], subject_id=subject_id, top_k=5)
        expected_kw = item["expected_phrase"].lower()
        if any(expected_kw in r["text"].lower() for r in results):
            hits += 1
    return round(hits / len(queries), 4) if queries else 0.0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.evaluate_metrics <ground_truth.json>")
        sys.exit(1)
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        data = json.load(f)
    if "bloom" in data:
        print("Bloom Macro F1:", evaluate_bloom_f1(data["bloom"]["y_true"], data["bloom"]["y_pred"]))
    if "duplicates" in data:
        print("Duplicate Precision:", evaluate_duplicate_precision(data["duplicates"]))
    if "retrieval" in data:
        print("Retrieval Recall@5:", evaluate_retrieval_recall_at_5(data["retrieval"]["queries"], data["retrieval"]["subject_id"]))