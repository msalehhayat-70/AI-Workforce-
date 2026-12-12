"""Agent catalogue: Manager sirf in agents ko steps de sakta hai. QA aur Manager plan ke steps mein nahi aate
(QA har run mein code khud chalata hai, Day 12)."""

AGENTS: dict[str, str] = {
    "research": "Searches the web and reads pages; returns findings with sources.",
    "data_analyst": "Cleans and analyses tabular data (CSV/XLSX); calculates numbers with code and prepares charts.",
    "content": "Writes clear, professional text (articles, emails, reports) from the findings of earlier steps.",
    "seo": "Audits a page or draft and suggests keywords and on-page fixes.",
    "developer": "Writes and debugs code, with an explanation.",
}

MAX_STEPS = 8
