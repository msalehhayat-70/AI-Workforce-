-- Migration 0001 undo: tables ulte order mein (children pehle).

DROP TABLE IF EXISTS memories;
DROP TABLE IF EXISTS files;
DROP TABLE IF EXISTS reports;
DROP TABLE IF EXISTS approvals;
DROP TABLE IF EXISTS qa_reviews;
DROP TABLE IF EXISTS tool_calls;
DROP TABLE IF EXISTS llm_usage;
DROP TABLE IF EXISTS events;
DROP TABLE IF EXISTS task_steps;
DROP TABLE IF EXISTS tasks;
DROP TABLE IF EXISTS refresh_tokens;
DROP TABLE IF EXISTS users;
