# Setup Guide

Abhi sirf documents hain, chalane wala code Day 2 se aayega.

## Pehle se install karein
- Git
- Python 3.11 ya naya
- Node.js 20 ya naya
- Docker Desktop
- VS Code (optional)

## Aaj: documents GitHub par daalna

1. GitHub par naya repository banayein: `ai-workforce` (README ke baghair).
2. Zip extract karein aur `ai-workforce` folder mein terminal kholein.
3. Chalayein:

```bash
git init
git add .
git commit -m "docs: add architecture and development plan"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/ai-workforce.git
git push -u origin main
```

## Agle din
Nayi zip ki files usi folder mein copy karein (replace allow karein), phir:

```bash
git status
git add .
git commit -m "feat: <us din ka kaam>"
git push
```

Commit se pehle `git status` dekhein: `.env` ya API key list mein nahi honi chahiye.

## Backend chalana (Day 2 se)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate     Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
pytest                      # 8 tests pass hone chahiye
uvicorn app.main:app --reload
```

Browser mein kholein: http://localhost:8000/api/v1/health aur http://localhost:8000/docs

## API keys (Day 8 se pehle zaroorat nahi)
- Gemini: Google AI Studio
- Tavily: tavily.com

Keys chat mein paste mat karein; sirf apni local `.env` file mein rakhein.
