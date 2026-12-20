"""Approvals aur delivery ki SQL (koi import nahi, taake psql mein asal string test ho).

Qaida: kuch bhi bhejne se pehle approval. Teen paik layer:
1. Yahan ki SQL: CLAIM_DELIVERY sirf `status = 'approved'` rows uthati hai.
2. Sender sirf claim ki hui row ka payload bhejta hai.
3. Database ka CHECK `ck_approvals_delivery_needs_approval`: pending/rejected row par delivery_status 'queued'/'sending'/'sent' ho hi nahi sakta."""

# Task complete + (agar user ne delivery chuni thi aur bhejne layak cheez hai) approval ek hi statement mein, fenced.
# Parameters: :id, :attempt, :result (JSON text), :payload (JSON text ya NULL: {"subject", "body", "sample"}).
# NULL payload = bhejne ko kuch nahi, task seedha completed. Warna task `waiting_approval` mein rukta hai aur approvals mein pending row banti hai.
COMPLETE_WITH_APPROVAL = """
WITH done AS (
    UPDATE tasks
    SET status = CASE WHEN delivery IS NOT NULL AND CAST(:payload AS jsonb) IS NOT NULL THEN 'waiting_approval' ELSE 'completed' END,
        result = CAST(:result AS jsonb),
        completed_at = CASE WHEN delivery IS NOT NULL AND CAST(:payload AS jsonb) IS NOT NULL THEN NULL ELSE now() END,
        locked_until = NULL
    WHERE id = :id AND attempts = :attempt AND status IN ('planning', 'running')
    RETURNING id, status, delivery
),
ins AS (
    INSERT INTO approvals (task_id, action_type, payload)
    SELECT id, 'send_' || (delivery ->> 'channel'),
           CAST(:payload AS jsonb) || jsonb_build_object('channel', delivery ->> 'channel', 'to', delivery -> 'to')
    FROM done WHERE status = 'waiting_approval'
    ON CONFLICT (task_id, action_type) DO NOTHING
    RETURNING id
)
SELECT done.id, done.status, done.delivery ->> 'channel' AS channel FROM done
"""

_SELECT = """
SELECT a.id, a.task_id, t.title AS task_title, a.action_type, a.payload, a.status, a.delivery_status, a.delivery_attempts,
       a.delivery_error, a.created_at, a.decided_at, a.delivered_at
FROM approvals a JOIN tasks t ON t.id = a.task_id
"""

# Parameters: :user_id, :status ('pending' | 'decided' | 'all'), :limit
LIST_APPROVALS = _SELECT + """
WHERE t.user_id = :user_id
  AND (:status = 'all' OR (:status = 'pending' AND a.status = 'pending') OR (:status = 'decided' AND a.status <> 'pending'))
ORDER BY a.created_at DESC, a.id
LIMIT :limit
"""

# Parameters: :id, :user_id
GET_APPROVAL = _SELECT + "WHERE a.id = :id AND t.user_id = :user_id"

# Faisla (approve ya reject): sirf maalik, sirf pending, ek hi dafa. Approve par delivery queue mein, reject par kuch nahi.
# Task `waiting_approval` se `completed`. Parameters: :id, :user_id, :decision ('approved' | 'rejected')
DECIDE = """
WITH a AS (
    UPDATE approvals
    SET status = :decision, decided_by = :user_id, decided_at = now(),
        delivery_status = CASE WHEN :decision = 'approved' THEN 'queued' ELSE 'none' END,
        deliver_after = CASE WHEN :decision = 'approved' THEN now() ELSE NULL END
    WHERE id = :id AND status = 'pending' AND task_id IN (SELECT id FROM tasks WHERE user_id = :user_id)
    RETURNING id, task_id, status, action_type
),
t AS (
    UPDATE tasks SET status = 'completed', completed_at = now()
    WHERE id = (SELECT task_id FROM a) AND status = 'waiting_approval'
    RETURNING id
)
SELECT a.id, a.task_id, a.status, a.action_type FROM a
"""

# Bhejna fail hua to user dobara bheje: sirf approved + failed row, sirf maalik. Parameters: :id, :user_id
RESEND = """
UPDATE approvals
SET delivery_status = 'queued', deliver_after = now(), delivery_error = NULL, delivery_attempts = 0, locked_until = NULL
WHERE id = :id AND status = 'approved' AND delivery_status = 'failed'
  AND task_id IN (SELECT id FROM tasks WHERE user_id = :user_id)
RETURNING id, task_id
"""

# Worker ek row uthata hai (SKIP LOCKED: do worker ek hi row nahi uthate). Sirf approved + queued + waqt aa chuka.
# Parameters: :lease_seconds
CLAIM_DELIVERY = """
UPDATE approvals
SET delivery_status = 'sending', delivery_attempts = delivery_attempts + 1,
    locked_until = now() + make_interval(secs => :lease_seconds)
WHERE id = (
    SELECT id FROM approvals
    WHERE status = 'approved' AND delivery_status = 'queued' AND deliver_after <= now()
    ORDER BY deliver_after, id
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
RETURNING id, task_id, action_type, payload, delivery_attempts
"""

# Bhejte waqt worker mar gaya: pata nahi mail gayi ya nahi. Chupke se dobara bhejna double mail ho sakta hai, is liye failed karte hain
# aur user ko saaf batate hain; wo khud "Send again" dabaye. Parameters: (koi nahi)
FAIL_STALE = """
UPDATE approvals
SET delivery_status = 'failed', locked_until = NULL,
    delivery_error = 'The worker stopped while sending, so it is not known whether this was delivered. Check, then send again if needed.'
WHERE status = 'approved' AND delivery_status = 'sending' AND locked_until < now()
RETURNING id, task_id
"""

# Bhej diya. Sirf wahi row jo abhi 'sending' hai. Parameters: :id
MARK_SENT = """
UPDATE approvals SET delivery_status = 'sent', delivered_at = now(), delivery_error = NULL, locked_until = NULL
WHERE id = :id AND status = 'approved' AND delivery_status = 'sending'
RETURNING task_id
"""

# Nakam: dobara koshish (backoff) ya aakhri baar failed. :retry_in_seconds NULL = dobara nahi. Parameters: :id, :error, :retry_in_seconds
MARK_FAILED = """
UPDATE approvals
SET delivery_status = CASE WHEN CAST(:retry_in_seconds AS integer) IS NULL THEN 'failed' ELSE 'queued' END,
    deliver_after = CASE WHEN CAST(:retry_in_seconds AS integer) IS NULL THEN deliver_after ELSE now() + make_interval(secs => CAST(:retry_in_seconds AS integer)) END,
    delivery_error = :error, locked_until = NULL
WHERE id = :id AND status = 'approved' AND delivery_status = 'sending'
RETURNING task_id, delivery_status
"""

# Task ka delivery chunna (task banate waqt). Parameters: :id, :user_id, :delivery (JSON text)
SET_TASK_DELIVERY = "UPDATE tasks SET delivery = CAST(:delivery AS jsonb) WHERE id = :id AND user_id = :user_id RETURNING id"
