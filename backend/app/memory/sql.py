LIST = "SELECT id, kind, content, source_task_id, created_at FROM memories WHERE user_id = :user_id ORDER BY created_at DESC, id LIMIT :limit"
COUNT = "SELECT COUNT(*) FROM memories WHERE user_id = :user_id"
# Pehle user ka advisory lock (transaction ke aakhir tak), phir cap-wali insert: do requests ek saath aayen to bhi 50 se upar nahi jata.
LOCK_USER = "SELECT pg_advisory_xact_lock(hashtextextended(CAST(:user_id AS text), 0))"
INSERT_CAPPED = """
INSERT INTO memories (user_id, kind, content)
SELECT :user_id, :kind, :content
WHERE (SELECT COUNT(*) FROM memories WHERE user_id = :user_id) < :cap
RETURNING id, kind, content, source_task_id, created_at
"""
DELETE_ONE = "DELETE FROM memories WHERE id = :id AND user_id = :user_id RETURNING id"
