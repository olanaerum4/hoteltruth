"""Prometheus-metrikker."""

from prometheus_client import Counter, Histogram

JOBS_CREATED = Counter("klipp_jobs_created_total", "Opprettede jobber", ["source"])
JOBS_FINISHED = Counter("klipp_jobs_finished_total", "Ferdige jobber", ["status"])
STEP_DURATION = Histogram(
    "klipp_step_duration_seconds",
    "Varighet per pipeline-steg",
    ["step", "status"],
    buckets=(0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600),
)
LLM_TOKENS = Counter("klipp_llm_tokens_total", "Tokenforbruk mot LLM", ["direction"])
LLM_CALLS = Counter("klipp_llm_calls_total", "Antall LLM-kall", ["outcome"])
CLIPS_RENDERED = Counter("klipp_clips_rendered_total", "Ferdig renderte klipp")
