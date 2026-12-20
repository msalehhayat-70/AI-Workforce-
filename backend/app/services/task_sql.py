"""Task retry ki SQL (koi import nahi, taake psql mein asal string test ho).

Sirf `failed` task, sirf uska maalik. Ek hi statement mein: queue mein wapas, result saaf, `attempt_base = attempts` (fencing token kabhi
peeche nahi jata, sirf is round ki ginti dobara shuru hoti hai), aur budget sirf barh sakta hai (GREATEST), ghat nahi.
Parameters: :id, :user_id, :budget (numeric ya NULL)"""

RETRY_TASK = """
UPDATE tasks
SET status = 'queued', result = NULL, completed_at = NULL, locked_until = NULL,
    attempt_base = attempts,
    budget_usd = GREATEST(budget_usd, COALESCE(CAST(:budget AS numeric), budget_usd))
WHERE id = :id AND user_id = :user_id AND status = 'failed'
RETURNING id, budget_usd
"""
