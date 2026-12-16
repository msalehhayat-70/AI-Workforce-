"""Step ki halat badalne ki SQL (koi import nahi, taake psql mein asal strings test hon).

Har statement fenced hai: task ab bhi isi worker ka ho (`attempts = :attempt`) aur `planning`/`running` mein ho. Cancel ya takeover ke baad
purana worker kuch nahi likh sakta. Status bhi check hota hai (pending -> running -> completed/failed, pending -> skipped), is liye
koi step do dafa shuru ya khatam nahi hota.
Parameters: :id (task), :attempt, :step_key"""

START_STEP = """
UPDATE task_steps s SET status = 'running', started_at = now()
FROM tasks t
WHERE s.task_id = :id AND s.step_key = :step_key AND s.status = 'pending'
  AND t.id = s.task_id AND t.attempts = :attempt AND t.status IN ('planning', 'running')
RETURNING s.id
"""

# + :output (json text)
FINISH_STEP = """
UPDATE task_steps s SET status = 'completed', output = CAST(:output AS jsonb), finished_at = now()
FROM tasks t
WHERE s.task_id = :id AND s.step_key = :step_key AND s.status = 'running'
  AND t.id = s.task_id AND t.attempts = :attempt AND t.status IN ('planning', 'running')
RETURNING s.id
"""

# + :error
FAIL_STEP = """
UPDATE task_steps s SET status = 'failed', error = :error, finished_at = now()
FROM tasks t
WHERE s.task_id = :id AND s.step_key = :step_key AND s.status = 'running'
  AND t.id = s.task_id AND t.attempts = :attempt AND t.status IN ('planning', 'running')
RETURNING s.id
"""

# + :error (wajah)
SKIP_STEP = """
UPDATE task_steps s SET status = 'skipped', error = :error, finished_at = now()
FROM tasks t
WHERE s.task_id = :id AND s.step_key = :step_key AND s.status = 'pending'
  AND t.id = s.task_id AND t.attempts = :attempt AND t.status IN ('planning', 'running')
RETURNING s.id
"""

# Parameters: :step_id, :verdict, :score, :issues (json text), :revision_no
INSERT_QA_REVIEW = """
INSERT INTO qa_reviews (step_id, verdict, score, issues, revision_no)
VALUES (:step_id, :verdict, :score, CAST(:issues AS jsonb), :revision_no)
"""

# Parameters: :task_id, :step_id, :type, :message, :payload (json text ya NULL)
STEP_EVENT = """
INSERT INTO events (task_id, step_id, type, message, payload)
VALUES (:task_id, :step_id, :type, :message, CAST(:payload AS jsonb))
"""
