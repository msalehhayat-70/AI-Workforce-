"""Worker ki saari SQL, ek jagah. Is file mein koi import nahi, taake tests inhi asal strings ko seedha psql mein chala sakein.

Queue ke teen usool:
1. Claim: `FOR UPDATE SKIP LOCKED` - jo row koi aur worker ne lock ki hai usay chhor kar agli le lo, is liye do workers ek task nahi uthate.
2. Lease: claim par `locked_until` aage set hota hai. Worker mar jaye to lease khatam hone par koi aur task utha leta hai.
   Retry from step (Day 16): `attempts` kabhi reset nahi hota. `attempt_base` uska hissa hai jo pichhle rounds ka tha, is liye "is round ki
   koshishein" = attempts - attempt_base.
3. Fencing: har claim `attempts` barhata hai. Worker apni `attempt` value saath rakhta hai aur har update mein `attempts = :attempt`
   lagata hai. Agar task kisi aur ne dobara claim kar liya (ya user ne cancel kar diya) to purane worker ke updates 0 rows badlate hain
   aur wo jaan jata hai ke ab task uska nahi.
"""

# Parameters: :max_attempts, :lease_seconds
CLAIM_NEXT = """
WITH next AS (
    SELECT id FROM tasks
    WHERE attempts - attempt_base < :max_attempts
      AND (status = 'queued' OR (status IN ('planning', 'running') AND locked_until < now()))
    ORDER BY created_at, id
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
UPDATE tasks t
SET status = 'planning',
    attempts = t.attempts + 1,
    locked_until = now() + (:lease_seconds * interval '1 second')
FROM next
WHERE t.id = next.id
RETURNING t.id, t.user_id, t.title, t.request, t.attempts, t.attempts - t.attempt_base AS run_attempt
"""

# Parameters: :id, :attempt, :lease_seconds
MARK_RUNNING = """
UPDATE tasks
SET status = 'running', locked_until = now() + (:lease_seconds * interval '1 second')
WHERE id = :id AND attempts = :attempt AND status = 'planning'
RETURNING id
"""

# Parameters: :id, :attempt, :lease_seconds
HEARTBEAT = """
UPDATE tasks
SET locked_until = now() + (:lease_seconds * interval '1 second')
WHERE id = :id AND attempts = :attempt AND status IN ('planning', 'running')
RETURNING id
"""

# Parameters: :id, :attempt, :result (JSON text)
COMPLETE = """
UPDATE tasks
SET status = 'completed', result = CAST(:result AS jsonb), completed_at = now(), locked_until = NULL
WHERE id = :id AND attempts = :attempt AND status IN ('planning', 'running')
RETURNING id
"""

# Parameters: :id, :attempt, :result (JSON text)
FAIL = """
UPDATE tasks
SET status = 'failed', result = CAST(:result AS jsonb), completed_at = now(), locked_until = NULL
WHERE id = :id AND attempts = :attempt AND status IN ('planning', 'running')
RETURNING id
"""

# Parameters: :id, :attempt
REQUEUE = """
UPDATE tasks
SET status = 'queued', locked_until = NULL
WHERE id = :id AND attempts = :attempt AND status IN ('planning', 'running')
RETURNING id
"""

# Retries khatam: task na "running" mein atka rahe (worker mar gaya) aur na "queued" mein (jisay ab koi claim nahi karega).
# Parameters: :max_attempts
FAIL_EXHAUSTED = """
UPDATE tasks
SET status = 'failed',
    result = jsonb_build_object('error', 'The worker stopped before finishing this task.'),
    completed_at = now(),
    locked_until = NULL
WHERE attempts - attempt_base >= :max_attempts
  AND (status = 'queued' OR (status IN ('planning', 'running') AND locked_until < now()))
RETURNING id
"""

# Parameters: :task_id, :type, :message, :payload (JSON text ya NULL)
INSERT_EVENT = """
INSERT INTO events (task_id, type, message, payload)
VALUES (:task_id, :type, :message, CAST(:payload AS jsonb))
"""
