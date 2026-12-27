import logging
import platform
import random
import re
import shutil
import subprocess
import webbrowser
from datetime import datetime
from urllib.parse import quote_plus

import psutil

from models import Note, User, db

JOKES = [
    "Why don't scientists trust atoms? Because they make up everything!",
    "What do you call a fish with no eyes? Fsh!",
    "Why was the math book sad? Because it had too many problems.",
    "Why did the scarecrow win an award? Because he was outstanding in his field.",
    "Parallel lines have so much in common. It's a shame they'll never meet.",
    "What do you call a fake noodle? An impasta.",
]

FALLBACKS = [
    "I heard '{cmd}', but I don't know that command yet. Try 'help'.",
    "I'm smart, but not THAT smart. Type 'help' to see what I can do.",
    "404: Command not found. Try 'help' for ideas.",
]

HELP_TEXT = (
    "Commands I understand:\n"
    "• Time & Date: 'time', 'date'\n"
    "• System: 'battery', 'lock screen'\n"
    "• Apps: 'open notepad', 'open calculator', 'open paint', 'open vscode', 'open chrome', 'open browser'\n"
    "• Web: 'search for <query>', 'google <query>', 'youtube <query>', 'play <query> on youtube'\n"
    "• Notes: 'remember that <note>', 'show notes', 'delete note <number>', 'clear notes'\n"
    "• Fun: 'joke', 'flip a coin', 'roll a dice'\n"
    "• Chat: 'hello', 'who are you', 'how are you', 'who made you', 'bye'"
)

APPS = {
    "notepad": {"Windows": ["notepad.exe"], "Darwin": ["open", "-a", "TextEdit"], "Linux": ["gedit"]},
    "calculator": {"Windows": ["calc.exe"], "Darwin": ["open", "-a", "Calculator"], "Linux": ["gnome-calculator"]},
    "paint": {"Windows": ["mspaint.exe"], "Linux": ["gimp"]},
    "vscode": {"Windows": ["code"], "Darwin": ["code"], "Linux": ["code"]},
}

LOCK_COMMANDS = {
    "Windows": ["rundll32.exe", "user32.dll,LockWorkStation"],
    "Darwin": ["pmset", "displaysleepnow"],
    "Linux": ["loginctl", "lock-session"],
}

APP_LABELS = {
    "notepad": "Notepad",
    "calculator": "Calculator",
    "paint": "Paint",
    "vscode": "Visual Studio Code",
}


def _has(text: str, pattern: str) -> bool:
    return re.search(pattern, text) is not None


def _open_app(name: str) -> str:
    if name == "browser":
        webbrowser.open_new_tab("about:blank")
        return "Opening your default browser."

    if name == "chrome":
        for bin_name in ("google-chrome", "chrome", "chromium", "chromium-browser"):
            path = shutil.which(bin_name)
            if path:
                subprocess.Popen([path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return "Opening Chrome."
        webbrowser.open_new_tab("about:blank")
        return "Chrome was not found, so I opened your default browser."

    os_name = platform.system()
    cmd = APPS.get(name, {}).get(os_name)
    if not cmd:
        return f"Opening {name} isn't supported on {os_name}."
    if not shutil.which(cmd[0]):
        return f"I couldn't find {APP_LABELS[name]} ({cmd[0]}) on this system."

    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Opening {APP_LABELS[name]}."


def _lock_screen() -> str:
    os_name = platform.system()
    cmd = LOCK_COMMANDS.get(os_name)
    if not cmd or not shutil.which(cmd[0]):
        return f"Locking the screen isn't supported on {os_name}."
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Locking the system. Goodbye!"
    except OSError as exc:
        logging.error("Lock screen failed: %s", exc)
        return "I couldn't lock the system due to an OS error."


def _battery_status() -> str:
    battery = psutil.sensors_battery()
    if battery is None:
        return "No battery was detected on this system."
    status = "plugged in" if battery.power_plugged else "running on battery"
    return f"System is at {round(battery.percent)}% and currently {status}."


def _user_notes(user: User) -> list[Note]:
    return Note.query.filter_by(user_id=user.id).order_by(Note.created_at.asc(), Note.id.asc()).all()


def _handle_notes(original: str, command: str, user: User) -> str | None:
    add_match = re.match(r"(?i)^(?:remember that|write down|take a note(?: that|:)?)\s*(.*)$", original)
    if add_match:
        content = add_match.group(1).strip()
        if not content:
            return "What would you like me to write down?"
        db.session.add(Note(user_id=user.id, content=content))
        db.session.commit()
        return f"I've saved that note: {content}"

    if _has(command, r"\b(?:show|list|read|my)\s+notes\b"):
        notes = _user_notes(user)
        if not notes:
            return "You don't have any saved notes yet. Try 'remember that buy milk'."
        return "Your notes:\n" + "\n".join(f"{i}. {n.content}" for i, n in enumerate(notes, 1))

    delete_match = re.search(r"\bdelete note\s+(\S+)", command)
    if delete_match:
        raw_idx = delete_match.group(1)
        if not raw_idx.isdigit():
            return "Please provide a valid note number, e.g. 'delete note 1'."
        idx = int(raw_idx)
        notes = _user_notes(user)
        if not 1 <= idx <= len(notes):
            return f"I couldn't find note #{idx}. You have {len(notes)} note(s)."
        note = notes[idx - 1]
        db.session.delete(note)
        db.session.commit()
        return f"Deleted note #{idx}: {note.content}"

    if _has(command, r"\bclear notes\b"):
        count = Note.query.filter_by(user_id=user.id).delete()
        db.session.commit()
        return f"Cleared {count} note(s)." if count else "You don't have any notes to clear."

    return None


def _handle_web(original: str, command: str) -> str | None:
    google_match = re.search(r"(?i)\b(?:search for|google)\s+(.+)$", original)
    if google_match:
        query = google_match.group(1).strip()
        webbrowser.open(f"https://www.google.com/search?q={quote_plus(query)}")
        return f"Searching Google for {query}."
    if _has(command, r"^(?:search for|google)$"):
        return "What would you like me to search for?"

    play_match = re.search(r"(?i)\bplay\s+(.+?)\s+on\s+youtube\b", original)
    yt_match = play_match or re.search(r"(?i)\byoutube\s+(?:play\s+|search\s+)?(.+)$", original)
    if yt_match:
        query = yt_match.group(1).strip()
        webbrowser.open(f"https://www.youtube.com/results?search_query={quote_plus(query)}")
        return f"Searching YouTube for {query}."
    if _has(command, r"\byoutube\b"):
        webbrowser.open("https://www.youtube.com")
        return "Opening YouTube."

    return None


def execute_command(raw_command: str, user: User, speak_fn=None) -> str:
    """Match a user command and return the assistant's reply."""
    original = raw_command.strip()
    command = original.lower()

    if not command:
        return "Please type or say a command."

    if _has(command, r"\b(?:help|what can you do|commands)\b"):
        return HELP_TEXT

    # Notes & web searches run first so words inside a note/query don't trigger other commands.
    for result in (_handle_notes(original, command, user), _handle_web(original, command)):
        if result is not None:
            return result

    # Apps
    app_match = re.search(r"\bopen (notepad|calculator|paint|chrome|browser|vscode|vs code|code)\b", command)
    if app_match:
        key = app_match.group(1)
        return _open_app("vscode" if key in {"vs code", "code"} else key)

    # System
    if _has(command, r"\b(?:battery|power status)\b"):
        return _battery_status()
    if _has(command, r"\block (?:pc|screen|computer)\b"):
        reply = _lock_screen()
        if speak_fn and reply.startswith("Locking"):
            speak_fn(reply)
        return reply

    # Time & date
    if _has(command, r"\btime\b"):
        return f"The current time is {datetime.now().strftime('%I:%M %p')}."
    if _has(command, r"\b(?:date|today)\b"):
        return f"Today's date is {datetime.now().strftime('%B %d, %Y')}."

    # Fun
    if _has(command, r"\b(?:joke|tell me something funny)\b"):
        return random.choice(JOKES)
    if _has(command, r"\b(?:flip a coin|toss)\b"):
        return f"I flipped a coin and it landed on {random.choice(['Heads', 'Tails'])}!"
    if _has(command, r"\b(?:dice|die)\b"):
        return f"You rolled a {random.randint(1, 6)}!"

    # Chat
    if _has(command, r"\bwho are you\b"):
        return "I am your personal assistant."
    if _has(command, r"\bhow are you\b"):
        return "I'm doing great! How can I help you?"
    if _has(command, r"\b(?:hello|hi|hey)\b"):
        return f"Hello {user.username}! Ready for your next command."
    if _has(command, r"\b(?:thank you|thanks)\b"):
        return "You are welcome!"
    if _has(command, r"\bwho (?:made|created) you\b"):
        return "I was built by Ak."
    if _has(command, r"\bi love you\b"):
        return "That's sweet, but I'm just code!"
    if _has(command, r"\bmake me a sandwich\b"):
        return "I have no hands. You make it."
    if _has(command, r"\b(?:goodbye|bye)\b"):
        return "Goodbye! I'll be here when you need me."

    return random.choice(FALLBACKS).format(cmd=original)
