"""Usage ki SQL. Har query `tasks.user_id = :user_id` se bandhi hai, yani sirf apna data. `since` UTC din ki shuruaat hai."""

TOTALS = """
SELECT COALESCE(SUM(u.cost_usd), 0) AS cost, COALESCE(SUM(u.input_tokens), 0) AS input_tokens,
       COALESCE(SUM(u.output_tokens), 0) AS output_tokens, COUNT(*) AS calls, COUNT(DISTINCT u.task_id) AS tasks
FROM llm_usage u JOIN tasks t ON t.id = u.task_id
WHERE t.user_id = :user_id AND u.created_at >= :since
"""

BY_DAY = """
SELECT (u.created_at AT TIME ZONE 'UTC')::date AS day, SUM(u.cost_usd) AS cost, COUNT(*) AS calls
FROM llm_usage u JOIN tasks t ON t.id = u.task_id
WHERE t.user_id = :user_id AND u.created_at >= :since
GROUP BY 1 ORDER BY 1
"""

BY_MODEL = """
SELECT u.provider, u.model, SUM(u.cost_usd) AS cost, COUNT(*) AS calls,
       SUM(u.input_tokens) AS input_tokens, SUM(u.output_tokens) AS output_tokens
FROM llm_usage u JOIN tasks t ON t.id = u.task_id
WHERE t.user_id = :user_id AND u.created_at >= :since
GROUP BY u.provider, u.model ORDER BY SUM(u.cost_usd) DESC, u.model
LIMIT 20
"""

BY_AGENT = """
SELECT COALESCE(s.agent, 'other') AS agent, SUM(u.cost_usd) AS cost, COUNT(*) AS calls
FROM llm_usage u JOIN tasks t ON t.id = u.task_id LEFT JOIN task_steps s ON s.id = u.step_id
WHERE t.user_id = :user_id AND u.created_at >= :since
GROUP BY 1 ORDER BY SUM(u.cost_usd) DESC, 1
LIMIT 20
"""

TASK_STATUS = """
SELECT t.status, COUNT(*) AS n FROM tasks t
WHERE t.user_id = :user_id AND t.created_at >= :since
GROUP BY t.status
"""
