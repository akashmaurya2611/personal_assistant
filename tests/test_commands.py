from types import SimpleNamespace
from unittest.mock import patch

from commands import HELP_TEXT, execute_command
from models import Note, User, db


def test_word_boundary_avoids_false_positives(app, user):
    # "this", "which", "sometimes", "update", "powerful" must NOT trigger hi/time/date/power
    for phrase in [
        "this is a random sentence",
        "which color is best",
        "sometimes I wonder",
        "please update my profile",
        "that is powerful stuff",
    ]:
        reply = execute_command(phrase, user)
        assert not reply.startswith("Hello "), f"False greeting for {phrase!r}: {reply}"
        assert "current time is" not in reply, f"False time match for {phrase!r}"
        assert "Today's date is" not in reply, f"False date match for {phrase!r}"
        assert "System is at" not in reply, f"False battery match for {phrase!r}"


def test_help_and_time_and_date(app, user):
    assert execute_command("help", user) == HELP_TEXT
    assert "The current time is" in execute_command("what time is it", user)
    assert "Today's date is" in execute_command("today's date", user)


def test_battery_handles_none(app, user):
    with patch("commands.psutil.sensors_battery", return_value=None):
        assert "No battery" in execute_command("battery status", user)

    fake_battery = SimpleNamespace(percent=82.4, power_plugged=True)
    with patch("commands.psutil.sensors_battery", return_value=fake_battery):
        reply = execute_command("battery", user)
        assert "82%" in reply
        assert "plugged in" in reply


def test_search_urls_are_encoded(app, user):
    with patch("commands.webbrowser.open") as mock_open:
        reply = execute_command("search for c++ & python?", user)
        assert "Searching Google for c++ & python?." == reply
        mock_open.assert_called_once_with(
            "https://www.google.com/search?q=c%2B%2B+%26+python%3F"
        )

    with patch("commands.webbrowser.open") as mock_open:
        reply = execute_command("play lo-fi beats & chill on youtube", user)
        assert "Searching YouTube for lo-fi beats & chill." == reply
        mock_open.assert_called_once_with(
            "https://www.youtube.com/results?search_query=lo-fi+beats+%26+chill"
        )


def test_notes_crud_is_user_scoped(app, user):
    other = User(username="charlie")
    other.set_password("secret123")
    db.session.add(other)
    db.session.commit()

    assert "don't have any saved notes" in execute_command("show notes", user)
    assert "saved that note: buy milk" in execute_command("remember that buy milk", user)
    assert "saved that note: google flask docs" in execute_command(
        "write down google flask docs", user
    )

    listed = execute_command("show notes", user)
    assert "1. buy milk" in listed
    assert "2. google flask docs" in listed

    # Other user cannot see alice's notes
    assert "don't have any saved notes" in execute_command("show notes", other)

    # Invalid delete index
    assert "couldn't find note #9" in execute_command("delete note 9", user)

    # Valid delete
    assert "Deleted note #1: buy milk" == execute_command("delete note 1", user)
    assert Note.query.filter_by(user_id=user.id).count() == 1

    # Clear
    assert "Cleared 1 note(s)." == execute_command("clear notes", user)
    assert Note.query.filter_by(user_id=user.id).count() == 0


def test_launch_app_uses_subprocess_not_os_system(app, user):
    with patch("commands.platform.system", return_value="Linux"), patch(
        "commands.shutil.which", return_value="/usr/bin/code"
    ), patch("commands.subprocess.Popen") as mock_popen:
        reply = execute_command("open vscode", user)
        assert reply == "Opening Visual Studio Code."
        mock_popen.assert_called_once()
        assert mock_popen.call_args[0][0] == ["code"]


def test_launch_app_missing_binary(app, user):
    with patch("commands.platform.system", return_value="Linux"), patch(
        "commands.shutil.which", return_value=None
    ):
        reply = execute_command("open notepad", user)
        assert "couldn't find" in reply
