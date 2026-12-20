DROP INDEX ix_approvals_delivery_queue;

DROP INDEX ux_approvals_task_action;

ALTER TABLE approvals DROP CONSTRAINT ck_approvals_delivery_needs_approval;

ALTER TABLE approvals DROP CONSTRAINT ck_approvals_delivery_attempts;

ALTER TABLE approvals DROP CONSTRAINT ck_approvals_delivery_status;

ALTER TABLE approvals DROP COLUMN locked_until;

ALTER TABLE approvals DROP COLUMN delivery_error;

ALTER TABLE approvals DROP COLUMN delivered_at;

ALTER TABLE approvals DROP COLUMN deliver_after;

ALTER TABLE approvals DROP COLUMN delivery_attempts;

ALTER TABLE approvals DROP COLUMN delivery_status;

ALTER TABLE tasks DROP CONSTRAINT ck_tasks_delivery_object;

ALTER TABLE tasks DROP COLUMN delivery;
