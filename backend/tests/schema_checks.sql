-- Schema ke behavioural checks. Sab kuch transaction mein chalta hai aur end par ROLLBACK, yani database ganda nahi hota.
-- Chalane ka tareeqa (migration ke baad):
--   docker compose exec -T db psql -U aiw -d aiw -v ON_ERROR_STOP=1 < backend/tests/schema_checks.sql
-- Koi check fail ho to psql error deta hai; sab pass hon to "ALL SCHEMA CHECKS PASSED" dikhta hai.

BEGIN;

DO $$
DECLARE
    uid uuid;
    uid2 uuid;
    tid uuid;
    tid2 uuid;
    sid uuid;
    n integer;
    e1 bigint;
    e2 bigint;
    checks integer := 0;
BEGIN
    -- 0. 12 tables maujood hain
    SELECT count(*) INTO n FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name IN
        ('users', 'refresh_tokens', 'tasks', 'task_steps', 'events', 'llm_usage',
         'tool_calls', 'qa_reviews', 'approvals', 'reports', 'files', 'memories');
    IF n <> 12 THEN RAISE EXCEPTION 'CHECK FAILED: expected 12 tables, found %', n; END IF;
    checks := checks + 1;

    INSERT INTO users (email, password_hash, name) VALUES ('Ali@Example.com', 'h', 'Ali') RETURNING id INTO uid;
    INSERT INTO users (email, password_hash, name) VALUES ('other@example.com', 'h', 'Other') RETURNING id INTO uid2;

    -- 1. email case-insensitive unique
    BEGIN
        INSERT INTO users (email, password_hash, name) VALUES ('ali@example.COM', 'h', 'Dup');
        RAISE EXCEPTION 'CHECK FAILED: duplicate email (different case) accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    checks := checks + 1;

    -- 2. ghalat role reject
    BEGIN
        INSERT INTO users (email, password_hash, name, role) VALUES ('r@example.com', 'h', 'R', 'superuser');
        RAISE EXCEPTION 'CHECK FAILED: invalid role accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    checks := checks + 1;

    INSERT INTO tasks (user_id, title, request) VALUES (uid, 'T1', 'do it') RETURNING id INTO tid;
    INSERT INTO tasks (user_id, title, request) VALUES (uid2, 'T2', 'do it') RETURNING id INTO tid2;

    -- 3. default status queued
    SELECT count(*) INTO n FROM tasks WHERE id = tid AND status = 'queued';
    IF n <> 1 THEN RAISE EXCEPTION 'CHECK FAILED: default task status is not queued'; END IF;
    checks := checks + 1;

    -- 4. ghalat task status reject
    BEGIN
        UPDATE tasks SET status = 'finished' WHERE id = tid;
        RAISE EXCEPTION 'CHECK FAILED: invalid task status accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    checks := checks + 1;

    -- 5. negative budget reject
    BEGIN
        UPDATE tasks SET budget_usd = -1 WHERE id = tid;
        RAISE EXCEPTION 'CHECK FAILED: negative budget accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    checks := checks + 1;

    -- 6. foreign key: na-maujood user ke saath task reject
    BEGIN
        INSERT INTO tasks (user_id, title, request) VALUES (gen_random_uuid(), 'X', 'x');
        RAISE EXCEPTION 'CHECK FAILED: task with unknown user accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    checks := checks + 1;

    INSERT INTO task_steps (task_id, step_key, agent, instruction) VALUES (tid, 's1', 'research', 'find') RETURNING id INTO sid;

    -- 7. ek task mein same step_key dobara reject
    BEGIN
        INSERT INTO task_steps (task_id, step_key, agent, instruction) VALUES (tid, 's1', 'seo', 'dup');
        RAISE EXCEPTION 'CHECK FAILED: duplicate step_key in same task accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    checks := checks + 1;

    -- 8. dusre task mein same step_key theek hai
    INSERT INTO task_steps (task_id, step_key, agent, instruction) VALUES (tid2, 's1', 'research', 'ok');
    checks := checks + 1;

    -- 9. ghalat agent reject
    BEGIN
        INSERT INTO task_steps (task_id, step_key, agent, instruction) VALUES (tid, 's2', 'hacker', 'x');
        RAISE EXCEPTION 'CHECK FAILED: invalid agent accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    checks := checks + 1;

    -- 10. qa score 0..100
    BEGIN
        INSERT INTO qa_reviews (step_id, verdict, score) VALUES (sid, 'pass', 101);
        RAISE EXCEPTION 'CHECK FAILED: qa score 101 accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    checks := checks + 1;

    -- 11. negative file size reject
    BEGIN
        INSERT INTO files (user_id, filename, mime, size_bytes, path) VALUES (uid, 'a.csv', 'text/csv', -5, '/x');
        RAISE EXCEPTION 'CHECK FAILED: negative file size accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    checks := checks + 1;

    -- 12. events ki id barhti hai (SSE ordering)
    INSERT INTO events (task_id, step_id, type, message) VALUES (tid, sid, 'step_started', 'a') RETURNING id INTO e1;
    INSERT INTO events (task_id, step_id, type, message) VALUES (tid, sid, 'step_done', 'b') RETURNING id INTO e2;
    IF e2 <= e1 THEN RAISE EXCEPTION 'CHECK FAILED: event ids not increasing'; END IF;
    checks := checks + 1;

    -- 13. step delete karne se event rehta hai, step_id NULL ho jati hai
    DELETE FROM task_steps WHERE id = sid;
    SELECT count(*) INTO n FROM events WHERE task_id = tid AND step_id IS NULL;
    IF n <> 2 THEN RAISE EXCEPTION 'CHECK FAILED: events not kept after step delete (found %)', n; END IF;
    checks := checks + 1;

    -- 14. user delete par sab children cascade
    INSERT INTO llm_usage (task_id, provider, model) VALUES (tid, 'gemini', 'm');
    INSERT INTO approvals (task_id, action_type) VALUES (tid, 'send_email');
    INSERT INTO reports (task_id, format, path) VALUES (tid, 'pdf', '/r.pdf');
    INSERT INTO files (user_id, task_id, filename, mime, size_bytes, path) VALUES (uid, tid, 'a.csv', 'text/csv', 10, '/x');
    INSERT INTO memories (user_id, kind, content, source_task_id) VALUES (uid, 'preference', 'short reports', tid);
    INSERT INTO refresh_tokens (user_id, token_hash, expires_at) VALUES (uid, 'hash1', now() + interval '7 days');
    DELETE FROM users WHERE id = uid;
    SELECT (SELECT count(*) FROM tasks WHERE user_id = uid)
         + (SELECT count(*) FROM events WHERE task_id = tid)
         + (SELECT count(*) FROM llm_usage WHERE task_id = tid)
         + (SELECT count(*) FROM approvals WHERE task_id = tid)
         + (SELECT count(*) FROM reports WHERE task_id = tid)
         + (SELECT count(*) FROM files WHERE user_id = uid)
         + (SELECT count(*) FROM memories WHERE user_id = uid)
         + (SELECT count(*) FROM refresh_tokens WHERE user_id = uid) INTO n;
    IF n <> 0 THEN RAISE EXCEPTION 'CHECK FAILED: % child rows left after user delete', n; END IF;
    checks := checks + 1;

    -- 15. dusre user ka data safe rehta hai
    SELECT count(*) INTO n FROM tasks WHERE id = tid2;
    IF n <> 1 THEN RAISE EXCEPTION 'CHECK FAILED: other user data was deleted'; END IF;
    checks := checks + 1;

    -- 16. zaroori indexes maujood hain
    SELECT count(*) INTO n FROM pg_indexes WHERE schemaname = 'public' AND indexname IN
        ('uq_users_email_lower', 'ix_tasks_user_created', 'ix_tasks_status_locked', 'ix_tasks_queue',
         'ix_events_task_id', 'ix_llm_usage_task');
    IF n <> 6 THEN RAISE EXCEPTION 'CHECK FAILED: expected 6 key indexes, found %', n; END IF;
    checks := checks + 1;

    RAISE NOTICE 'ALL SCHEMA CHECKS PASSED (% checks)', checks;
END
$$;

ROLLBACK;
