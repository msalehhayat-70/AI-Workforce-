-- Day 16: retry from step. `attempts` fencing token hai aur kabhi peeche nahi jana chahiye (purana worker nayi attempt se na takraye).
-- Is liye retry par attempts reset nahi hota; `attempt_base` yaad rakhta hai ke is round ki ginti kahan se shuru hui.
-- Koshishein ginne ke liye: attempts - attempt_base.
ALTER TABLE tasks ADD COLUMN attempt_base integer NOT NULL DEFAULT 0;

ALTER TABLE tasks ADD CONSTRAINT ck_tasks_attempt_base CHECK (attempt_base >= 0 AND attempt_base <= attempts);
