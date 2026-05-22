import os
import subprocess
import sounddevice as sd
import numpy as np
import speech_recognition as sr
import pyttsx3
import logging
import webbrowser
from datetime import datetime
import random  # Required for selecting random jokes and sassy replies
import psutil

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

# --- 1. CONFIGURATION & LOGGING ---
# Setup logging to see errors in the terminal
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

app = Flask(__name__)
app.secret_key = b'_5#y2L"F4Q8z\n\xec]/'

# --- 2. DATABASE SETUP ---
# FIX: Use os.path.abspath to ensure the DB is always created in the right folder
basedir = os.path.abspath(os.path.dirname(__file__))
db_path = os.path.join(basedir, 'instance', 'assistant.db')

app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{db_path}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# --- 3. DATABASE MODELS ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Chat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    message = db.Column(db.String(500))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

# --- 4. TEXT-TO-SPEECH FUNCTION ---
def speak(text):
    """
    Initializes the TTS engine locally inside the function.
    This prevents Flask from crashing due to threading conflicts.
    """
    try:
        engine = pyttsx3.init()
        
        # ADJUST SPEED: 145 is a conversational pace (Default is ~200)
        engine.setProperty('rate', 145) 
        
        # SELECT VOICE: Try to find a female voice (usually index 1)
        voices = engine.getProperty('voices')
        if len(voices) > 1:
            engine.setProperty('voice', voices[1].id)
        else:
            engine.setProperty('voice', voices[0].id)
            
        # Speak the text
        engine.say(text)
        engine.runAndWait()
        
        # Stop engine to release resources
        engine.stop()
        
    except Exception as e:
        logging.error(f"TTS Error: {e}")

# --- 5. AUDIO RECORDING FUNCTION ---
def record_audio(duration=5, fs=44100):
    """
    Records audio from the default microphone for a set duration.
    """
    logging.info("Recording audio...")
    try:
        # Use sounddevice to record raw audio data
        recording = sd.rec(int(duration * fs), samplerate=fs, channels=1)
        sd.wait() # Wait until recording is finished
        return recording
    except Exception as e:
        logging.error(f"Microphone error: {e}")
        return None

# --- 6. DATA LISTS (Jokes & Humor) ---
jokes = [
    "Why don't scientists trust atoms? Because they make up everything!",
    "What do you call a fish with no eyes? Fsh!",
    "Why was the math book sad? Because it had too many problems.",
    "I told my wife she was drawing her eyebrows too high. She looked surprised.",
    "Why did the scarecrow win an award? Because he was outstanding in his field.",
    "Parallel lines have so much in common. It’s a shame they’ll never meet.",
    "What do you call a fake noodle? A sad-pasta."
]

# --- 7. ROUTE HANDLERS ---

@app.route('/')
def index():
    # Redirect to home if logged in, otherwise login page
    if 'username' in session:
        return redirect(url_for('home'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Check if user already exists
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('register'))
            
        # Create new user
        new_user = User(username=username)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Validate credentials
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            session['username'] = username
            flash('Logged in successfully.', 'success')
            return redirect(url_for('home'))
        else:
            flash('Invalid credentials', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    flash('Logged out successfully.', 'success')
    return redirect(url_for('login'))

@app.route('/home')
def home():
    # Protect the route - login required
    if 'username' not in session:
        return redirect(url_for('login'))
    return render_template('index.html', username=session['username'])

@app.route('/listen', methods=['POST'])
def listen():
    """
    Handles the Voice-to-Text Logic
    """
    duration = 5
    fs = 44100
    text = ""
    
    recording = record_audio(duration=duration, fs=fs)
    if recording is not None:
        try:
            # Convert numpy array to correct format for SpeechRecognition
            audio_data = np.int16(recording * 32767).flatten().tobytes()
            recognizer = sr.Recognizer()
            audio = sr.AudioData(audio_data, fs, 2)
            
            try:
                # Use Google's API for recognition
                text = recognizer.recognize_google(audio)
                logging.info(f"Google Recognized: {text}")
            except sr.UnknownValueError:
                logging.info("Google could not understand audio")
            except sr.RequestError:
                logging.error("Google API unavailable")
                
        except Exception as e:
            logging.error(f"Processing audio failed: {e}")

    return jsonify({"text": text})

@app.route('/process', methods=['POST'])
def process_command():
    """
    The Brains: Takes a text command and decides what to do.
    """
    # Security check
    if 'username' not in session:
        return jsonify({"response": "Unauthorized", "redirect": url_for('login')}), 401

    command = request.form.get('command', '').lower()
    response_text = ""
    
    # 1. Save user's message to DB
    user = User.query.filter_by(username=session['username']).first()
    if user:
        db.session.add(Chat(user_id=user.id, message=command))
        db.session.commit()

    try:
        # --- A. SYSTEM APPS (Windows) ---
        if 'open notepad' in command:
            os.system('start notepad')
            response_text = 'Opening Notepad.'
        elif 'open calculator' in command:
            os.system('start calc')
            response_text = 'Opening Calculator.'
        elif 'open paint' in command:
            os.system('start mspaint')
            response_text = 'Opening Paint.'
        elif 'open chrome' in command:
            webbrowser.open_new_tab('about:blank')
            response_text = 'Opening Chrome.'
        elif 'open vscode' in command or 'open code' in command:
            os.system('code') # Requires VS Code in system PATH
            response_text = 'Opening Visual Studio Code.'

        # --- B. TIME & DATE ---
        elif 'time' in command:
            current_time = datetime.now().strftime("%I:%M %p")
            response_text = f"The current time is {current_time}."
        elif 'date' in command:
            current_date = datetime.now().strftime("%B %d, %Y")
            response_text = f"Today's date is {current_date}."

        # --- C. WEB SEARCHES ---
        elif 'search for' in command or 'google' in command:
            # Strip keywords to find the query
            search_term = command.replace('search for', '').replace('google', '').strip()
            if search_term:
                url = f"https://www.google.com/search?q={search_term}"
                webbrowser.open(url)
                response_text = f"Searching Google for {search_term}."
            else:
                response_text = "What would you like me to search for?"
        
        elif 'youtube' in command:
            search_term = command.replace('youtube', '').replace('play', '').strip()
            if search_term:
                url = f"https://www.youtube.com/results?search_query={search_term}"
                webbrowser.open(url)
                response_text = f"Searching YouTube for {search_term}."
            else:
                webbrowser.open("https://www.youtube.com")
                response_text = "Opening YouTube."

        # --- D. JOKES ---
        elif 'joke' in command or 'tell me something funny' in command:
            response_text = random.choice(jokes)

        # --- E. CONVERSATION ---
        elif 'who are you' in command:
            response_text = "I am your personal assistant."
        elif 'how are you' in command:
            response_text = "I'm functioning perfectly! How can I help you?"
        elif 'hello' in command or 'hi' in command:
            response_text = f"Hello {session['username']}! Ready for your next command."
        elif 'thank you' in command or 'thanks' in command:
            response_text = "You are welcome!"
        
        # --- BATTERY STATUS ---
        elif 'battery' in command or 'power' in command:
            battery = psutil.sensors_battery()
            percent = battery.percent
            plugged = battery.power_plugged
            status = "plugged in" if plugged else "running on battery"
            response_text = f"System is at {percent}% and currently {status}."

        # --- LOCK WINDOWS (Privacy) ---
        elif 'lock pc' in command or 'lock screen' in command:
            response_text = "Locking the system. Goodbye!"
            speak(response_text) # Speak before locking
            os.system('rundll32.exe user32.dll,LockWorkStation')
            return jsonify({"response": response_text})

        # --- TAKE A NOTE ---
        elif 'remember that' in command or 'write down' in command:
            note = command.replace('remember that', '').replace('write down', '').strip()
            with open("notes.txt", "a") as f:
                f.write(f"{datetime.now()}: {note}\n")
            response_text = f"I've written that down: {note}"
            
        # --- COIN FLIP ---
        elif 'flip a coin' in command or 'toss' in command:
            outcome = random.choice(['Heads', 'Tails'])
            response_text = random.choice([f"I flipped a coin and it landed on... {outcome}!",
                                          f"The coin spins in the air... and it's {outcome}!",
                                          f"You got {outcome} on the coin flip!",
                                          f"The result of the coin toss is {outcome}.",
                                          f"After a quick flip, it's {outcome}!"])

        # --- ROLL A DICE ---
        elif 'dice' in command:
            roll = random.randint(1, 6)
            roll_response = [f"The die tumbles across the table... it stops, revealing a {roll}",
                             f"You rolled a {roll}!",
                             f"The result of the dice roll is {roll}.",
                             f"After a dramatic roll, you got a {roll}.",
                             f"The Fate have spoken! It is a {roll}."]
            response_text = random.choice(roll_response)
            
        # --- CREATOR ---
        elif 'who made you' in command or 'who created you' in command:
            response_text = "I was forged in the fires of code by Ak. He is a legend."

        # --- LOVE ---
        elif 'i love you' in command:
            replies = [
                "That's sweet, but I'm just code.",
                "I'm flattered, but my heart is made of silicon.",
                "Let's just be friends."
            ]
            response_text = random.choice(replies)

        # --- SASSY REFUSAL (Make me a sandwich) ---
        elif 'make me a sandwich' in command:
            response_text = "I have no hands. You make it."
            
        # --- GOODBYE ---
        elif 'goodbye' in command or 'bye' in command:
            response_text = "Goodbye! I'll be here when you need me."
            # Optional: You could actually kill the app here, but usually better to just reply.

        # --- F. FALLBACK (With Sassy Personality) ---
        else:
            # If the command isn't recognized, give a deadpan/sassy response
            sassy_errors = [
                f"I heard '{command}', but frankly, I have no idea what that means.",
                "My developers forgot to program me for that. Blame them.",
                "Is that a command? Or are you just making noises?",
                "I'm smart, but not THAT smart. Try something else.",
                f"I'm ignoring '{command}' because I don't want to do it.",
                "404 Error: Command not found. Did you type it with your elbows?"
            ]
            response_text = random.choice(sassy_errors)

        # 2. Save assistant's response to DB
        if user:
            db.session.add(Chat(user_id=user.id, message=response_text))
            db.session.commit()
            
        # 3. Speak the response
        speak(response_text)

    except Exception as e:
        logging.error(f"Command Execution Error: {e}")
        response_text = f"Error executing command: {str(e)}"

    return jsonify({"response": response_text})

if __name__ == '__main__':
    # Ensure 'instance' folder exists before creating DB
    if not os.path.exists(os.path.join(basedir, 'instance')):
        os.makedirs(os.path.join(basedir, 'instance'))
        
    with app.app_context():
        db.create_all()
        
    app.run(debug=True)