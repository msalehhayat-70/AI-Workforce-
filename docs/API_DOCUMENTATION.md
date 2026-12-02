# API Plan

Base: `/api/v1`. Auth: `Authorization: Bearer <access_token>`. Status: **planned, abhi implement nahi**.

| Method | Endpoint | Kaam |
|---|---|---|
| GET | /health | Service check |
| POST | /auth/register | Account |
| POST | /auth/login | Access token + refresh cookie |
| POST | /auth/refresh | Naya access token |
| POST | /auth/logout | Refresh revoke |
| GET | /auth/me | Current user |
| POST | /tasks | Naya task (202 Accepted) |
| GET | /tasks | History, filter + pagination |
| GET | /tasks/{id} | Detail, plan, steps, result |
| POST | /tasks/{id}/input | Manager ke sawal ka jawab |
| POST | /tasks/{id}/plan/approve | Plan preview approve |
| POST | /tasks/{id}/cancel | Rokna |
| POST | /tasks/{id}/retry | Failed step se dobara |
| GET | /tasks/{id}/events | SSE live stream |
| GET | /tasks/{id}/logs | Execution logs |
| POST | /files | Upload |
| GET | /approvals | Pending approvals |
| POST | /approvals/{id}/decision | approve / reject |
| POST | /tasks/{id}/reports | PDF/DOCX banana |
| GET | /reports/{id}/download | Download |
| GET | /agents | Agent catalogue |
| GET | /usage/summary | Tokens aur cost |
| GET, DELETE | /memories, /memories/{id} | Memory dekhna / hatana |

Example:

```http
POST /api/v1/tasks
{ "request": "Mere shoe store ka competitor report banao", "file_ids": [], "budget_usd": 0.50 }

202 Accepted
{ "id": "<uuid>", "status": "queued" }
```

Error format: `{ "error": { "code": "TASK_NOT_FOUND", "message": "...", "request_id": "..." } }`

SSE events authenticated fetch-stream se parhe jayenge; token URL mein nahi jayega.
