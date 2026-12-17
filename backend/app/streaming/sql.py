"""Stream ki SQL. Alag file taake asal Postgres par seedha test ho sake.

Events: `id > :after` AKELA kaafi nahi. Do parallel steps alag connections se event likhte hain; id commit se pehle milti hai,
is liye id 11 id 12 ke BAAD commit ho sakti hai aur sirf `id > last` poll 11 ko hamesha ke liye chhor deta. Is liye pichhle
10 second ki events bhi dobara li jati hain (transaction chhoti hoti hai); generator `sent` se duplicate rokta hai.
ORDER BY: nayi rows (id > after) pehle, phir window wali purani. Warna 10s mein 200+ events hon to purani 200 baar baar aati
rehti aur nayi kabhi nahi pohanchti.
"""

EVENTS = """
SELECT id, step_id, type, message, created_at
FROM events
WHERE task_id = :task_id AND (id > :after OR created_at > now() - interval '10 seconds')
ORDER BY (id > :after) DESC, id
LIMIT 200
"""

TASK_STATUS = "SELECT status FROM tasks WHERE id = :task_id"

STEP_STATUSES = "SELECT id, status FROM task_steps WHERE task_id = :task_id ORDER BY created_at, id"
