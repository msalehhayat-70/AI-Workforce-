-- Day 17: approvals + delivery (email, signed webhook). n8n nahi, sab apne code mein.
-- tasks.delivery: user ne task banate waqt kya chuna: {"channel": "email", "to": "a@b.com"} ya {"channel": "webhook"}. NULL = bhejna nahi.
ALTER TABLE tasks ADD COLUMN delivery jsonb;

ALTER TABLE tasks ADD CONSTRAINT ck_tasks_delivery_object CHECK (delivery IS NULL OR jsonb_typeof(delivery) = 'object');

-- approvals: decision ke baad bhejne ki halat (worker bhejta hai).
ALTER TABLE approvals ADD COLUMN delivery_status text NOT NULL DEFAULT 'none';

ALTER TABLE approvals ADD COLUMN delivery_attempts integer NOT NULL DEFAULT 0;

ALTER TABLE approvals ADD COLUMN deliver_after timestamptz;

ALTER TABLE approvals ADD COLUMN delivered_at timestamptz;

ALTER TABLE approvals ADD COLUMN delivery_error text;

ALTER TABLE approvals ADD COLUMN locked_until timestamptz;

ALTER TABLE approvals ADD CONSTRAINT ck_approvals_delivery_status CHECK (delivery_status IN ('none', 'queued', 'sending', 'sent', 'failed'));

ALTER TABLE approvals ADD CONSTRAINT ck_approvals_delivery_attempts CHECK (delivery_attempts >= 0);

-- "Approval ke baghair kuch na jaye": database khud rok deta hai. Bhejne ki koi bhi halat (queued/sending/sent/failed) sirf approved row par mumkin hai.
ALTER TABLE approvals ADD CONSTRAINT ck_approvals_delivery_needs_approval CHECK (delivery_status = 'none' OR status = 'approved');

-- Ek task ke liye ek action ek hi dafa (resume ya dobara complete hone par double approval nahi banti).
CREATE UNIQUE INDEX ux_approvals_task_action ON approvals (task_id, action_type);

CREATE INDEX ix_approvals_delivery_queue ON approvals (deliver_after) WHERE delivery_status = 'queued';
