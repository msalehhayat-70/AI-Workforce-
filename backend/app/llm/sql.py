"""LLM usage ki SQL (koi import nahi, taake tests asal Postgres par inhi strings ko chala sakein)."""

# Parameters: :task_id. Row na mile to task maujood nahi.
BUDGET_AND_SPENT = """
SELECT t.budget_usd,
       COALESCE((SELECT SUM(u.cost_usd) FROM llm_usage u WHERE u.task_id = t.id), 0) AS spent
FROM tasks t
WHERE t.id = :task_id
"""

# Parameters: :task_id, :step_id (NULL ho sakta hai), :provider, :model, :input_tokens, :output_tokens, :cost_usd, :latency_ms
INSERT_USAGE = """
INSERT INTO llm_usage (task_id, step_id, provider, model, input_tokens, output_tokens, cost_usd, latency_ms)
VALUES (:task_id, :step_id, :provider, :model, :input_tokens, :output_tokens, :cost_usd, :latency_ms)
"""

# Parameters: :task_id
USAGE_SUMMARY = """
SELECT COUNT(*) AS calls,
       COALESCE(SUM(input_tokens), 0) AS input_tokens,
       COALESCE(SUM(output_tokens), 0) AS output_tokens,
       COALESCE(SUM(cost_usd), 0) AS cost_usd
FROM llm_usage
WHERE task_id = :task_id
"""
