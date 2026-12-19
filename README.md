# Zimlinks — Zimbabwe WhatsApp Group Directory

Standalone Flask + SQLite directory for WhatsApp group invite links (`https://chat.whatsapp.com/...`), with:
- Search, category filtering, and location filtering
- Click tracking via `/go/<id>` redirect
- User accounts with hashed passwords (`Werkzeug`)
- Group submission, ownership delete, and spam/broken-link reporting

## Run Locally

```bash
cd zimlinks_app
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**.

## Deploy on Render

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Env var: `SECRET_KEY` (random string)
