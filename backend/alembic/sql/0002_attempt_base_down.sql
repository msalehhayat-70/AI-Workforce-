ALTER TABLE tasks DROP CONSTRAINT ck_tasks_attempt_base;

ALTER TABLE tasks DROP COLUMN attempt_base;
