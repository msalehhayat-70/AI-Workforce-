"""Task se juri file dhoondne ki SQL (worker ke liye). Raw SQL, taake asli Postgres par seedha check ho sake."""

FILE_FOR_TASK = """
SELECT id, filename, path, size_bytes
FROM files
WHERE task_id = :task_id
ORDER BY created_at, id
LIMIT 1
"""

# Atomic: sirf apni (user_id) aur abhi tak kisi task se na juri file; do tasks ek hi file nahi le sakte.
ATTACH_FILE = """
UPDATE files SET task_id = :task_id
WHERE id = :file_id AND user_id = :user_id AND task_id IS NULL
RETURNING id
"""
