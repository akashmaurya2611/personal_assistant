# Personal Assistant

A Flask-based personal assistant web app with user authentication, persistent chat history, per-user notes, system utilities, and optional voice input/output.

## Features

- **Auth & Security:** Session-based login/register with password hashing, CSRF protection (`Flask-WTF`), `POST`-only logout, input validation, and environment-configured secrets.
- **Persistent Chat & Notes:** SQLite-backed chat history (with `user`/`assistant` roles and clear button) and per-user notes (`remember that`, `show notes`, `delete note`, `clear notes`).
- **Voice Support (Optional):** Background-threaded TTS via `pyttsx3`, plus STT via Google Speech Recognition with offline `PocketSphinx` fallback. Runs cleanly without audio dependencies in headless environments.
- **Cross-Platform Commands:** Uses `subprocess.Popen` and `urllib.parse.quote_plus` with word-boundary intent matching.

## Project Structure

```text
app.py                  # App factory (create_app) and entry point
config.py               # Environment-driven configuration
models.py               # SQLAlchemy models (User, Chat, Note) + schema migration
commands.py             # Regex command router and cross-platform handlers
services/voice.py       # Optional STT/TTS service with background TTS queue
routes/auth.py          # /register, /login, /logout (POST)
routes/assistant.py     # /, /home, /listen, /process, /history/clear
templates/              # Jinja2 templates
static/                 # CSS and JavaScript assets
tests/                  # pytest test suite
```

## Setup

1. Create and activate a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

2. Install core dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. *(Optional)* Install voice dependencies:
   ```bash
   # Linux system packages needed for audio & TTS:
   # sudo apt-get install portaudio19-dev espeak-ng
   pip install -r requirements-voice.txt
   ```

4. Configure environment variables:
   ```bash
   cp .env.example .env
   # Generate a secret key:
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

5. Run the app:
   ```bash
   python app.py
   ```
   Or with Flask CLI:
   ```bash
   flask --app app run
   ```

## Supported Commands

- **Help:** `help`, `what can you do`
- **Time & Date:** `what time is it`, `today's date`
- **System:** `battery status`, `lock screen`
- **Apps:** `open notepad`, `open calculator`, `open paint`, `open vscode`, `open chrome`, `open browser`
- **Web Search:** `search for <query>`, `google <query>`, `youtube <query>`, `play <query> on youtube`
- **Notes:** `remember that <note>`, `write down <note>`, `show notes`, `delete note <number>`, `clear notes`
- **Fun:** `tell me a joke`, `flip a coin`, `roll a dice`
- **Chat:** `hello`, `who are you`, `how are you`, `who made you`, `thank you`, `bye`

## Running Tests

```bash
pytest
```
