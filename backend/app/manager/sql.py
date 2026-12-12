"""Plan save karne ki SQL. Is file mein koi import nahi, taake tests inhi asal strings ko seedha psql mein chala sakein.

Teeno statements ek transaction mein chalte hain (store.py). SAVE_PLAN fenced hai: `attempts = :attempt` ka matlab purana worker
(jis ka task cancel ya takeover ho chuka) plan nahi likh sakta."""

# Parameters: :id, :attempt, :plan (json text)
SAVE_PLAN = """
UPDATE tasks SET plan = CAST(:plan AS jsonb)
WHERE id = :id AND attempts = :attempt AND status IN ('planning', 'running')
RETURNING id
"""

# Parameters: :id. Dobara plan banne (retry) par purane steps hat jate hain, is liye duplicates nahi banti.
DELETE_STEPS = "DELETE FROM task_steps WHERE task_id = :id"

# created_at = clock_timestamp(): `now()` ek transaction mein sab steps ke liye same hota hai, to API (ORDER BY created_at, id)
# unhein random uuid order mein deti. clock_timestamp() insert ka asal order mehfooz rakhta hai.
# Parameters: :task_id, :step_key, :agent, :instruction, :depends_on (json text)
INSERT_STEP = """
INSERT INTO task_steps (task_id, step_key, agent, instruction, depends_on, created_at)
VALUES (:task_id, :step_key, :agent, :instruction, CAST(:depends_on AS jsonb), clock_timestamp())
"""
