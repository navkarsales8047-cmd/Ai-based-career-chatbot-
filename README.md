# Career Guidance Chatbot

A lightweight career-guidance chatbot powered by Google's Gemini API. The project includes a responsive web interface and a Python server; it does not require a frontend build step or a database.

## Features

- Ask career questions and keep recent conversation context.
- Get practical, supportive guidance for career exploration, skills, interviews, and job searches.
- Use your own Gemini API key on the server; it is never sent to the browser.
- Chat messages are sent to Google Gemini for replies and are not saved by this app.
- Run locally with Python's standard library.

## Requirements

- Python 3.10 or newer
- A Gemini API key

## Run locally

From the project root, create a local environment file and add your API key:

```powershell
Copy-Item backend\.env.example backend\.env
notepad backend\.env
```

Set `GEMINI_API_KEY` in `backend\.env`. Then start the app:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe backend\server.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

On macOS or Linux, copy the example with `cp backend/.env.example backend/.env` and run `python3 backend/server.py`.

The server binds to `127.0.0.1` by default. You can set `HOST`, `PORT`, and `GEMINI_MODEL` in the environment before starting it. The default model is `gemini-2.5-flash`.

## Run tests

From the project root:

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
```

## Project layout

```text
.
├── backend/
│   ├── .env.example       # Safe configuration template
│   ├── server.py          # HTTP server and Gemini API integration
│   └── tests/             # Backend unit tests
├── frontend/
│   ├── app.js             # Chat interface behavior
│   ├── index.html         # Page structure
│   └── styles.css         # Responsive styles
├── .gitignore
└── README.md
```

## GitHub and API-key safety

- Never commit `backend/.env`, API keys, or other credentials. The root `.gitignore` excludes local environment files.
- The previous `backend/.env` was tracked by Git. If it contained a real key, revoke or rotate that key in Google AI Studio before publishing. Removing a file from the latest commit does not erase it from Git history; if the repository was already pushed, follow GitHub's sensitive-data removal guidance after rotating the key.
- Generated Chroma database files and Python bytecode are local-only and ignored.

Career suggestions are informational and can be inaccurate; verify important decisions with trusted people and authoritative sources.
Messages are sent to Google Gemini to generate answers. Avoid sharing sensitive personal information and review Google's current API data policies.
