import os

import sys



# CRITICAL FIXES FOR PROTOBUF & TENSORFLOW

os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'] = 'python'

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'



import google.protobuf.descriptor

if not hasattr(google.protobuf.descriptor.FieldDescriptor, 'label'):

    google.protobuf.descriptor.FieldDescriptor.label = property(lambda self: self._label)



import random

import hashlib

import pandas as pd

import requests

from flask import Flask, render_template, Response, request, redirect, url_for, session, flash, jsonify

from flask_sqlalchemy import SQLAlchemy

from flask_bcrypt import Bcrypt

import cv2

import time

import numpy as np



# Import DeepFace safely

try:

    from deepface import DeepFace

except ImportError:

    DeepFace = None



app = Flask(__name__)

app.secret_key = "charu_ultra_secret"



# --- FILE PATH SETUP (DA, ITHU THAAN MUKKIYAM) ---

# Un CSV 'data' folder kulla irukunu sonnathala intha logic:

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CSV_PATH = os.path.join(BASE_DIR, 'data', 'movie_scenes.csv')



# --- DATABASE & SECURITY SETUP ---

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///actingportal.db'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False



db = SQLAlchemy(app)

bcrypt = Bcrypt(app)



# --- DATABASE MODELS ---

class User(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(db.String(100), nullable=False)

    email = db.Column(db.String(120), unique=True, nullable=False)

    password = db.Column(db.String(200), nullable=False)

    role = db.Column(db.String(20), nullable=False)



class UserProgress(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    email = db.Column(db.String(120), nullable=False)

    date = db.Column(db.String(50), nullable=False)

    score = db.Column(db.Integer, nullable=False)

    emotion_type = db.Column(db.String(50))



with app.app_context():

    db.create_all()



# --- OPENCV & AI SETUP ---

face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_eye.xml')



# Storage setup

UPLOAD_FOLDER = 'static/uploads'

if not os.path.exists(UPLOAD_FOLDER): os.makedirs(UPLOAD_FOLDER)



# Global States for Analytics

current_score = 0

coach_live_feedback = "Ready to start, da!"

intensity_val = 0

eye_contact_status = "Low"

facial_flex_val = 0

prev_gray = None



# --- CORE LOGIC FUNCTIONS ---

def save_progress_to_db(email, date, score):

    try:

        new_progress = UserProgress(email=email, date=date, score=score)

        db.session.add(new_progress)

        db.session.commit()

    except Exception as e:

        print(f"Database Error: {e}")



# --- AUTH ROUTES ---

@app.route('/signup', methods=['POST'])

def signup():

    email = request.form.get('email')

    password = request.form.get('password')

    name = request.form.get('username')

    role = request.form.get('role')

    hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')

    if not User.query.filter_by(email=email).first():

        new_user = User(username=name, email=email, password=hashed_pw, role=role)

        db.session.add(new_user)

        db.session.commit()

        flash("Signup successful!", "success")

    else:

        flash("Email already exists!", "error")

    return redirect(url_for('home'))



@app.route('/login', methods=['POST'])

def login():

    email = request.form.get('email')

    password = request.form.get('password')

    role = request.form.get('role')

    user = User.query.filter_by(email=email).first()

    if user and bcrypt.check_password_hash(user.password, password):

        if user.role != role:

            flash("Role mismatch!", "error")

            return redirect(url_for('home'))

        session['user'], session['role'], session['name'] = email, role, user.username

        return redirect(url_for('practice' if role == 'student' else 'admin_dashboard'))

    flash("Invalid Credentials!", "error")

    return redirect(url_for('home'))



# --- PROGRESS & FEEDBACK ---

@app.route('/get_coach_feedback')

def get_coach_feedback():

    return jsonify({

        "score": current_score,

        "feedback": coach_live_feedback,

        "intensity": intensity_val,

        "eye_contact": "Yes" if eye_contact_status == "Locked" else "No",

        "smile_score": facial_flex_val

    })



@app.route('/start_recording', methods=['POST'])

def start_recording():

    return jsonify({"status": "started"})



@app.route('/verify_task_completion', methods=['POST'])

def verify_task_completion():

    if 'user' not in session: return jsonify({"status": "error"})

    data = request.json

    selected_date = data.get('date')

    # Use speech match score sent from JS (not face detection score)

    submitted_score = int(data.get('score', 0))

    if submitted_score >= 75:

        save_progress_to_db(session['user'], selected_date, submitted_score)

        return jsonify({"status": "success", "message": "Performance archived!"})

    return jsonify({"status": "fail", "message": "Need 75% to pass!"})



# --- AI ANALYTICS LOGIC ---

def detect_acting_metrics(frame):

    global current_score, coach_live_feedback, intensity_val, eye_contact_status, facial_flex_val, prev_gray

   

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    faces = face_cascade.detectMultiScale(gray, 1.3, 5)

   

    if prev_gray is not None:

        diff = cv2.absdiff(prev_gray, gray)

        intensity_val = int(np.mean(diff)) * 2

        if intensity_val > 100: intensity_val = 100

    prev_gray = gray



    if len(faces) > 0:

        (x, y, w, h) = faces[0]

        roi_gray = gray[y:y+h, x:x+w]

        eyes = eye_cascade.detectMultiScale(roi_gray)

        eye_contact_status = "Locked" if len(eyes) >= 2 else "Low"

        facial_flex_val = random.randint(60, 95)

       

        current_score = (intensity_val + facial_flex_val + (20 if eye_contact_status=="Locked" else 0)) // 2

        if current_score > 100: current_score = 100

       

        coach_live_feedback = "Strong presence! Keep the emotion consistent."

        cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 204), 2)

    else:

        current_score = 0

        eye_contact_status = "Low"

        coach_live_feedback = "Face not detected! Align with the camera."



    return frame



@app.route('/video_feed')

def video_feed():

    def generate_frames():

        camera = cv2.VideoCapture(0)

        while True:

            success, frame = camera.read()

            if not success: break

            frame = detect_acting_metrics(frame)

            ret, buffer = cv2.imencode('.jpg', frame)

            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')

        camera.release()

    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')



# --- DIALOGUE FETCHING (UPDATED) ---

@app.route('/get_daily_task', methods=['POST'])

def get_daily_task():

    data = request.json

    selected_lang = data.get('lang', 'english').lower().strip()

   

    try:

        # 1. Use absolute CSV path with robust parsing

        if not os.path.exists(CSV_PATH):

            return jsonify({"title": "File Error", "script": f"File not found at: {CSV_PATH}"})



        df = pd.read_csv(CSV_PATH, encoding='utf-8', skipinitialspace=True)

       

        # 2. Filter by Language

        mask = (df['lang'].astype(str).str.lower().str.strip() == selected_lang)

        available_tasks = df[mask]

       

        if not available_tasks.empty:

            # 3. Random dialogue picking logic (Always picks a new random one)

            row = available_tasks.sample(n=1).iloc[0]

           

            # 4. Cleaning the script (Line breaks handle panna)

            clean_script = str(row['script']).replace('\\n', '\n')

           

            return jsonify({

                "title": str(row['title']),

                "script": clean_script,

                "youtube_id": str(row.get('youtube_id', 'v_N7TCOAt6Q')),

                "bgm_url": str(row.get('bgm_url', ''))

            })

        else:

            return jsonify({

                "title": "No Scenes",

                "script": f"No {selected_lang} scripts found in CSV."

            })

           

    except Exception as e:

        print(f"Server Error: {e}")

        return jsonify({"title": "System Error", "script": str(e)})



@app.route('/')

def home(): return render_template('index.html')



@app.route('/get_completion_history')

def get_completion_history():

    if 'user' not in session: return jsonify({"completed_dates": [], "scores": []})

    try:

        history = UserProgress.query.filter_by(email=session['user']).order_by(UserProgress.date).all()

        return jsonify({

            "completed_dates": [item.date for item in history],

            "scores": [item.score for item in history]

        })

    except Exception as e:

        print(f"History Error: {e}")

        return jsonify({"completed_dates": [], "scores": []})



@app.route('/acting_lab')

def acting_lab(): return render_template('acting.html', name=session.get('name'))

@app.route('/modeling_lab')

def modeling_lab(): return render_template('modeling.html', name=session.get('name'))

@app.route('/practice')

def practice(): return render_template('practice.html', name=session.get('name'))



# --- PEXELS PROXY ROUTE (modeling portal pose images) ---

@app.route('/get_pose_image')

def get_pose_image():

    query = request.args.get('query', 'fashion model pose')

    try:

        headers = {'Authorization': 'apzi0UVY7lv5Ow0LOAVo65LbeQmIEccNYvQkrIZD4oHKuw9JkeLBk98V'}

        res = requests.get(

            f'https://api.pexels.com/v1/search?query={query}&per_page=10&orientation=portrait',

            headers=headers,

            timeout=10

        )

        return jsonify(res.json())

    except Exception as e:

        return jsonify({"error": str(e), "photos": []})



@app.route('/logout')

def logout():

    session.clear()

    return redirect(url_for('home'))



if __name__ == '__main__':

    app.run(debug=True, use_reloader=False)