import logging
import platform
import random
import re
import shutil
import subprocess
import webbrowser
from datetime import datetime
from typing import Callable, Optional
from urllib.parse import quote_plus

import psutil

from models import Note, User, db

JOKES = [
    "Why don't scientists trust atoms? Because they make up everything!",
    "What do you call a fish with no eyes? Fsh!",
    "Why was the math book sad? Because it had too many problems.",
    "I told my wife she was drawing her eyebrows too high. She looked surprised.",
    "Why did the scarecrow win an award? Because he was outstanding in his field.",
    "Parallel lines have so much in common. It's a shame they'll never meet.",
    "What do you call a fake noodle? An impasta.",
]

SASSY_FALLBACKS = [
    "I heard '{cmd}', but frankly, I have no idea what that means. Try 'help'.",
    "My developers forgot to program me for that. Try typing 'help' to see what I can do.",
    "Is that a command, or are you just making noises? Type 'help' for ideas.",
    "I'm smart, but not THAT smart. Try 'help' for supported commands.",
    "I'm ignoring '{cmd}' because I have no clue what you want. Try 'help'.",
    "404 Error: Command not found. Did you type it with your elbows?",
]

HELP_TEXT = (
    "Here's what I can do:\n"
    "• Time & Date: 'what time is it', 'today's date'\n"
    "• System: 'battery status', 'lock screen'\n"
    "• Apps: 'open notepad', 'open calculator', 'open paint', 'open vscode', 'open browser'\n"
    "• Web Search: 'search for <query>', 'google <query>', 'youtube <query>'\n"
    "• Notes: 'remember that <note>', 'show notes', 'delete note <number>', 'clear notes'\n"
    "• Fun: 'tell me a joke', 'flip a coin', 'roll a dice'\n"
    "• Chat: 'hello', 'who are you', 'how are you', 'who made you', 'bye'"
)


def _match_word(text: str, *patterns: str) -> bool:
    return any(re.search(pattern, text) for pattern in patterns)


def _extract_after(text: str, patterns: tuple[str, ...]) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return text[match.end():].strip()
    return None


def _launch_app(app_key: str) -> str:
    os_name = platform.system()

    app_commands = {
        "notepad": {
            "Windows": (["notepad.exe"], "Notepad"),
            "Darwin": (["open", "-a", "TextEdit"], "TextEdit"),
            "Linux": (["gedit"], "text editor"),
        },
        "calculator": {
            "Windows": (["calc.exe"], "Calculator"),
            "Darwin": (["open", "-a", "Calculator"], "Calculator"),
            "Linux": (["gnome-calculator"], "Calculator"),
        },
        "paint": {
            "Windows": (["mspaint.exe"], "Paint"),
            "Darwin": (None, "Paint"),
            "Linux": (["gimp"], "GIMP"),
        },
        "vscode": {
            "Windows": (["code"], "Visual Studio Code"),
            "Darwin": (["code"], "Visual Studio Code"),
            "Linux": (["code"], "Visual Studio Code"),
        },
    }

    if app_key == "browser":
        webbrowser.open_new_tab("about:blank")
        return "Opening your default browser."

    if app_key == "chrome":
        chrome_bin = (
            shutil.which("google-chrome")
            or shutil.which("chrome")
            or shutil.which("chromium")
            or shutil.which("chromium-browser")
        )
        if chrome_bin:
            subprocess.Popen([chrome_bin], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "Opening Chrome."
        webbrowser.open_new_tab("about:blank")
        return "Chrome was not found on PATH, so I opened your default browser instead."

    entry = app_commands.get(app_key, {}).get(os_name)
    if not entry or entry[0] is None:
        return f"Opening {app_key} isn't supported on {os_name}."

    cmd, label = entry
    if shutil.which(cmd[0]) is None:
        return f"I couldn't find {label} ({cmd[0]}) on this system."

    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Opening {label}."


def _lock_system() -> str:
    os_name = platform.system()
    if os_name == "Windows":
        cmd = ["rundll32.exe", "user32.dll,LockWorkStation"]
    elif os_name == "Darwin":
        cmd = ["pmset", "displaysleepnow"]
    elif os_name == "Linux" and shutil.which("loginctl"):
        cmd = ["loginctl", "lock-session"]
    else:
        return f"Locking the screen isn't supported on {os_name}."

    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Locking the system. Goodbye!"
    except OSError as exc:
        logging.error("Failed to lock system: %s", exc)
        return "I couldn't lock the system due to an OS error."


def _get_battery_status() -> str:
    battery = psutil.sensors_battery()
    if battery is None:
        return "No battery was detected on this system."
    percent = round(battery.percent)
    status = "plugged in" if battery.power_plugged else "running on battery"
    return f"System is at {percent}% and currently {status}."


def _add_note(user: User, content: str) -> str:
    if not content:
        return "What would you like me to write down?"
    db.session.add(Note(user_id=user.id, content=content))
    db.session.commit()
    return f"I've saved that note: {content}"


def _list_notes(user: User) -> str:
    notes = (
        Note.query.filter_by(user_id=user.id)
        .order_by(Note.created_at.asc(), Note.id.asc())
        .all()
    )
    if not notes:
        return "You don't have any saved notes yet. Try 'remember that buy milk'."
    lines = [f"{idx}. {note.content}" for idx, note in enumerate(notes, start=1)]
    return "Your notes:\n" + "\n".join(lines)


def _delete_note(user: User, index_str: str) -> str:
    if not index_str.isdigit():
        return "Please provide a valid note number, e.g. 'delete note 1'."
    idx = int(index_str)
    notes = (
        Note.query.filter_by(user_id=user.id)
        .order_by(Note.created_at.asc(), Note.id.asc())
        .all()
    )
    if idx < 1 or idx > len(notes):
        return f"I couldn't find note #{idx}. You have {len(notes)} note(s)."
    note = notes[idx - 1]
    deleted_text = note.content
    db.session.delete(note)
    db.session.commit()
    return f"Deleted note #{idx}: {deleted_text}"


def _clear_notes(user: User) -> str:
    deleted = Note.query.filter_by(user_id=user.id).delete()
    db.session.commit()
    if deleted == 0:
        return "You don't have any notes to clear."
    return f"Cleared {deleted} note(s)."


def execute_command(
    raw_command: str,
    user: User,
    speak_fn: Optional[Callable[[str], object]] = None,
) -> str:
    """Parse and execute a user command, returning the assistant's reply text."""
    original = raw_command.strip()
    command = original.lower()

    if not command:
        return "Please type or say a command."

    # --- HELP ---
    if _match_word(command, r"\bhelp\b", r"\bwhat can you do\b", r"\bcommands\b"):
        return HELP_TEXT

    # --- NOTES (check before generic greetings/keywords so note text doesn't collide) ---
    note_content = _extract_after(
        original,
        (
            r"(?i)^\s*(?:remember that|write down|take a note(?: that|:)?)\s*",
        ),
    )
    if note_content is not None:
        return _add_note(user, note_content)

    if _match_word(command, r"\b(?:show|list|read|my)\s+notes\b"):
        return _list_notes(user)

    delete_match = re.search(r"\bdelete note\s+(\S+)", command)
    if delete_match:
        return _delete_note(user, delete_match.group(1))

    if _match_word(command, r"\bclear notes\b"):
        return _clear_notes(user)

    # --- WEB SEARCHES ---
    google_query = _extract_after(
        original,
        (r"(?i)\b(?:search for|google)\s+",),
    )
    if google_query is not None or _match_word(command, r"^\s*(?:search for|google)\s*$"):
        if google_query:
            url = f"https://www.google.com/search?q={quote_plus(google_query)}"
            webbrowser.open(url)
            return f"Searching Google for {google_query}."
        return "What would you like me to search for?"

    play_on_yt = re.search(r"(?i)\bplay\s+(.+?)\s+on\s+youtube\b", original)
    youtube_query = (
        play_on_yt.group(1).strip()
        if play_on_yt
        else _extract_after(original, (r"(?i)\byoutube\s+(?:play\s+|search\s+)?",))
    )
    if youtube_query is not None or _match_word(command, r"\byoutube\b"):
        if youtube_query:
            url = f"https://www.youtube.com/results?search_query={quote_plus(youtube_query)}"
            webbrowser.open(url)
            return f"Searching YouTube for {youtube_query}."
        webbrowser.open("https://www.youtube.com")
        return "Opening YouTube."

    # --- SYSTEM APPS ---
    if _match_word(command, r"\bopen notepad\b"):
        return _launch_app("notepad")
    if _match_word(command, r"\bopen calculator\b"):
        return _launch_app("calculator")
    if _match_word(command, r"\bopen paint\b"):
        return _launch_app("paint")
    if _match_word(command, r"\bopen chrome\b"):
        return _launch_app("chrome")
    if _match_word(command, r"\bopen browser\b"):
        return _launch_app("browser")
    if _match_word(command, r"\bopen (?:vscode|vs code|code)\b"):
        return _launch_app("vscode")

    # --- SYSTEM STATUS & LOCK ---
    if _match_word(command, r"\bbattery\b", r"\bpower status\b"):
        return _get_battery_status()

    if _match_word(command, r"\block (?:pc|screen|computer)\b"):
        reply = _lock_system()
        if speak_fn and reply.startswith("Locking"):
            speak_fn(reply)
        return reply

    # --- TIME & DATE ---
    if _match_word(command, r"\btime\b"):
        current_time = datetime.now().strftime("%I:%M %p")
        return f"The current time is {current_time}."
    if _match_word(command, r"\bdate\b", r"\btoday\b"):
        current_date = datetime.now().strftime("%B %d, %Y")
        return f"Today's date is {current_date}."

    # --- JOKES & GAMES ---
    if _match_word(command, r"\bjoke\b", r"\btell me something funny\b"):
        return random.choice(JOKES)

    if _match_word(command, r"\bflip a coin\b", r"\btoss(?: a coin)?\b"):
        outcome = random.choice(["Heads", "Tails"])
        return random.choice(
            [
                f"I flipped a coin and it landed on... {outcome}!",
                f"The coin spins in the air... and it's {outcome}!",
                f"You got {outcome} on the coin flip!",
                f"The result of the coin toss is {outcome}.",
                f"After a quick flip, it's {outcome}!",
            ]
        )

    if _match_word(command, r"\bdice\b", r"\bdie\b"):
        roll = random.randint(1, 6)
        return random.choice(
            [
                f"The die tumbles across the table... it stops, revealing a {roll}.",
                f"You rolled a {roll}!",
                f"The result of the dice roll is {roll}.",
                f"After a dramatic roll, you got a {roll}.",
                f"Fate has spoken! It is a {roll}.",
            ]
        )

    # --- CONVERSATION ---
    if _match_word(command, r"\bwho are you\b"):
        return "I am your personal assistant."
    if _match_word(command, r"\bhow are you\b"):
        return "I'm functioning perfectly! How can I help you?"
    if _match_word(command, r"\bhello\b", r"\bhi\b", r"\bhey\b"):
        return f"Hello {user.username}! Ready for your next command."
    if _match_word(command, r"\bthank you\b", r"\bthanks\b"):
        return "You are welcome!"
    if _match_word(command, r"\bwho (?:made|created) you\b"):
        return "I was forged in the fires of code by Ak. He is a legend."
    if _match_word(command, r"\bi love you\b"):
        return random.choice(
            [
                "That's sweet, but I'm just code.",
                "I'm flattered, but my heart is made of silicon.",
                "Let's just be friends.",
            ]
        )
    if _match_word(command, r"\bmake me a sandwich\b"):
        return "I have no hands. You make it."
    if _match_word(command, r"\bgoodbye\b", r"\bbye\b"):
        return "Goodbye! I'll be here when you need me."

    return random.choice(SASSY_FALLBACKS).format(cmd=original)
