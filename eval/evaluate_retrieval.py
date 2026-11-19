import json
import time
from pathlib import Path
from backend.app.services.retrieval import RetrievalService

def evaluate_retrieval_benchmark(dataset_path: str = "eval/sample_questions.json", k: int = 5):
    """Evaluates Recall@K and search latency against evaluation questions."""
    path = Path(dataset_path)
    if not path.exists():
        print(f"Dataset {dataset_path} not found.")
        return

    with open(path, "r", encoding="utf-8") as f:
        questions = json.load(f)

    retrieval = RetrievalService()
    hits_found = 0
    total_time = 0.0

    print(f"\n--- Running Retrieval Evaluation (Total Queries: {len(questions)}, K={k}) ---")
    for q in questions:
        query_text = q["question"]
        expected_page = q.get("expected_page")

        start = time.perf_counter()
        results = retrieval.search_hybrid(query_text, k=k)
        elapsed = time.perf_counter() - start
        total_time += elapsed

        # Check if any returned chunk hits the target page
        matched = any(h.page_start <= expected_page <= h.page_end for h in results) if expected_page else False
        if matched:
            hits_found += 1

        print(f"Query: '{query_text[:50]}...' | Latency: {elapsed*1000:.1f}ms | Recall Hit: {matched}")

    recall_at_k = hits_found / len(questions) if questions else 0.0
    avg_latency = total_time / len(questions) if questions else 0.0

    print("\n--- Benchmark Summary ---")
    print(f"Recall@{k}: {recall_at_k:.2f} (Target: >= 0.80)")
    print(f"Avg Search Latency: {avg_latency*1000:.1f}ms (Target: < 2000ms)")

if __name__ == "__main__":
    evaluate_retrieval_benchmark()
