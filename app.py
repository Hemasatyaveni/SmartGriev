import os
from datetime import datetime
from dotenv import load_dotenv
from werkzeug.utils import secure_filename
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    jsonify,
)
from urllib.parse import unquote
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from flask_socketio import SocketIO
from sqlalchemy import func
import joblib
from openai import OpenAI
from image_text_match import image_text_similarity
import pytz

def format_datetime(dt):
    if not dt:
        return ""
    ist = pytz.timezone("Asia/Kolkata")
    return dt.replace(tzinfo=pytz.utc).astimezone(ist).strftime("%d %b %Y, %I:%M %p")



ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

load_dotenv()
HF_TOKEN = os.getenv("HF_TOKEN")
FLASK_SECRET = os.getenv("FLASK_SECRET", "change_this_secret")

app = Flask(__name__, static_folder="static", template_folder="templates")
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="threading"
)
print("🟢 Socket.IO server initialized")
app.secret_key = FLASK_SECRET
CORS(app)



UPLOAD_FOLDER = "static/uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return "." in filename and \
           filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///grievance.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)


# ------------------ ML MODELS ------------------
category_model = joblib.load("models/category_model.joblib")
priority_model = joblib.load("models/priority_model.joblib")

print("✅ ML models loaded")


hf_client = None
if HF_TOKEN:
    try:
        hf_client = OpenAI(base_url="https://router.huggingface.co/v1", api_key=HF_TOKEN)
        print("✅ HF router client ready.")
    except Exception as e:
        hf_client = None
        print("⚠️ Failed to create HF client:", repr(e))
else:
    print("⚠️ HF_TOKEN not set. /chat will be unavailable.")



def generate_auto_remark(description):
    desc = description.lower()

    if "garbage" in desc or "trash" in desc or "waste" in desc:
        return "Your complaint has been registered. The sanitation department will address the garbage issue shortly."

    if "pothole" in desc or "road" in desc:
        return "Road maintenance team has been notified. Inspection will be done soon."

    if "water" in desc or "leak" in desc or "sewage" in desc:
        return "Water department has been alerted. Necessary action will be taken."

    if "electric" in desc or "street light" in desc:
        return "Electricity department has received your complaint and will resolve it shortly."

    if "accident" in desc:
        return "Concerned authorities have been informed. Emergency response will be initiated."

    return "Your complaint has been received and is under initial review."






class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)  
    role = db.Column(db.String(20), default="user")  

    complaints = db.relationship("Complaint", backref="user", lazy=True)


class Complaint(db.Model):
    __tablename__ = "complaints"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    location = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)

    image_path = db.Column(db.String(300))  

    predicted_category = db.Column(db.String(100))
    priority = db.Column(db.String(20))
    status = db.Column(db.String(20), default="Pending")

    remark = db.Column(db.String(300))   


    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

with app.app_context():
    db.create_all()

    admin_email = "admin@example.com"
    admin = User.query.filter_by(email=admin_email).first()

    if not admin:
        admin = User(name="Admin", email=admin_email, password="admin123", role="admin")
        db.session.add(admin)
        db.session.commit()
        print("✅ Default admin created: admin@example.com / admin123")


@app.route("/")
def index():
    return render_template("home.html")


@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/register", methods=["GET", "POST"])
def user_register():
    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        password = request.form.get("password")

        if not (name and email and password):
            return "Please fill all fields.", 400

        if User.query.filter_by(email=email).first():
            return "Email already exists. Please login.", 400

        user = User(name=name, email=email, password=password, role="user")
        db.session.add(user)
        db.session.commit()
        return redirect(url_for("user_login"))

    return render_template("user_register.html")


@app.route("/login", methods=["GET", "POST"])
def user_login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        user = User.query.filter_by(email=email, password=password, role="user").first()
        if user:
            session["user_id"] = user.id
            session["role"] = "user"
            return redirect(url_for("user_dashboard"))

        return "Invalid credentials.", 401

    return render_template("user_login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/user/dashboard")
def user_dashboard():
    if "user_id" not in session or session.get("role") != "user":
        return redirect(url_for("user_login"))

    user_id = session["user_id"]
    complaints = (
        Complaint.query.filter_by(user_id=user_id)
        .order_by(Complaint.created_at.desc())
        .all()
    )
    return render_template(
    "user_dashboard.html",
    complaints=complaints,
    format_datetime=format_datetime
)
@app.route("/user/submit", methods=["GET"])
def submit_complaint_page():
    if "user_id" not in session or session.get("role") != "user":
        return redirect(url_for("user_login"))

    return render_template("submit_complaint.html")

@app.route("/user/submit", methods=["POST"])
def submit_complaint():
    try:
        # ---------------- SESSION CHECK ----------------
        if "user_id" not in session or session.get("role") != "user":
            return jsonify({
                "success": False,
                "message": "Session expired. Please login again."
            })

        # ---------------- INPUT ----------------
        location = request.form.get("location")
        description = request.form.get("description")
        image = request.files.get("image")

        if not location or not description or not image:
            return jsonify({
                "success": False,
                "message": "All fields including image are required."
            })

        if not allowed_file(image.filename):
            return jsonify({
                "success": False,
                "message": "Only JPG, JPEG, PNG, WEBP images are allowed."
            })

        # ---------------- SAVE IMAGE ----------------
        ext = image.filename.rsplit(".", 1)[1].lower()
        filename = secure_filename(f"{datetime.utcnow().timestamp()}.{ext}")
        full_image_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        image.save(full_image_path)

        image_path = f"uploads/{filename}"

        # ---------------- CLIP VALIDATION ----------------
        similarity_score = image_text_similarity(full_image_path, description)
        SIMILARITY_THRESHOLD = 0.25

        if similarity_score < SIMILARITY_THRESHOLD:
            if os.path.exists(full_image_path):
                os.remove(full_image_path)

            return jsonify({
                "success": False,
                "message": "Uploaded image does not match the complaint description."
            })

        # ---------------- DUPLICATE CHECK ----------------
        desc_lower = description.lower()

        existing = Complaint.query.filter(
            Complaint.location == location,
            Complaint.status.in_(["Pending", "In-Progress"])
        ).all()

        for old in existing:
            if desc_lower in old.description.lower() or old.description.lower() in desc_lower:
                if os.path.exists(full_image_path):
                    os.remove(full_image_path)

                return jsonify({
                    "success": False,
                    "message": "A similar complaint is already reported in this area."
                })

        # ---------------- ML PREDICTION ----------------
        predicted_category = category_model.predict([description])[0]
        priority = priority_model.predict([description])[0]

        # ---------------- REMARK ----------------
        auto_remark = generate_auto_remark(description)

        # ---------------- SAVE ----------------
        complaint = Complaint(
            user_id=session["user_id"],
            location=location,
            description=description,
            image_path=image_path,
            predicted_category=predicted_category,
            priority=priority,
            status="Pending",
            remark=auto_remark
        )

        db.session.add(complaint)
        db.session.commit()

        # ---------------- SOCKET ----------------
        socketio.emit(
            "new_complaint",
            {
                "message": "🚨 New Issue Raised!",
                "location": location,
                "priority": priority
            }
        )

        return jsonify({
            "success": True,
            "redirect": url_for("user_dashboard")
        })

    except Exception as e:
        print("❌ SUBMIT COMPLAINT ERROR:", e)
        return jsonify({
            "success": False,
            "message": "Internal server error. Please try again."
        })
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        admin = User.query.filter_by(email=email, password=password, role="admin").first()
        if admin:
            session["admin_id"] = admin.id
            session["role"] = "admin"
            return redirect(url_for("admin_dashboard"))

        return "Invalid admin credentials.", 401

    return render_template("admin_login.html")

@app.route("/admin/dashboard")
def admin_dashboard():
    if "admin_id" not in session or session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    complaints = Complaint.query.all()

    priority_order = {"High": 1, "Medium": 2, "Low": 3}
    complaints_sorted = sorted(
        complaints,
        key=lambda c: (priority_order.get(c.priority, 4), -c.created_at.timestamp()),
    )

    total_complaints = len(complaints)

    status_counts = (
        db.session.query(Complaint.status, func.count(Complaint.id))
        .group_by(Complaint.status)
        .all()
    )
    status_dict = {status: count for status, count in status_counts}

    category_counts = (
        db.session.query(Complaint.predicted_category, func.count(Complaint.id))
        .group_by(Complaint.predicted_category)
        .all()
    )

    return render_template(
        "admin_dashboard.html",
        complaints=complaints_sorted,
        total_complaints=total_complaints,
        status_dict=status_dict,
        category_counts=category_counts,
        format_datetime=format_datetime 
    )


@app.route("/admin/category/<path:category_name>")
def admin_category_view(category_name):
    if "admin_id" not in session or session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    category_name = unquote(category_name)

    complaints = (
        Complaint.query
        .filter(Complaint.predicted_category == category_name)
        .order_by(Complaint.created_at.desc())
        .all()
    )

    return render_template(
        "admin_category.html",
        complaints=complaints,
        category_name=category_name
    )



@app.route("/admin/update_status/<int:complaint_id>", methods=["POST"])
def admin_update_status(complaint_id):
    if "admin_id" not in session or session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    new_status = request.form.get("status")
    complaint = Complaint.query.get_or_404(complaint_id)
    complaint.status = new_status
    db.session.commit()

    return redirect(url_for("admin_dashboard"))
@app.route("/admin/delete_complaint/<int:complaint_id>", methods=["POST"])
def admin_delete_complaint(complaint_id):
    if "admin_id" not in session or session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    complaint = Complaint.query.get_or_404(complaint_id)

    if complaint.image_path:
        image_full_path = os.path.join("static", complaint.image_path)
        if os.path.exists(image_full_path):
            os.remove(image_full_path)

    db.session.delete(complaint)
    db.session.commit()

    return redirect(url_for("admin_dashboard"))

@app.route("/test-alert")
def test_alert():
    socketio.emit(
        "new_complaint",
        {
            "message": "🚨 TEST ALERT",
            "location": "TEST LOCATION",
            "priority": "HIGH"
        }
    )
    print("🚨 TEST ALERT SENT FROM /test-alert")
    return "Test alert sent"

@app.route("/api/predict", methods=["POST"])
def api_predict():
    data = request.get_json() or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "send JSON with 'text' field"}), 400

    # ML prediction
    category = category_model.predict([text])[0]
    priority = priority_model.predict([text])[0]

    return jsonify({"category": category, "priority": priority})

LOCAL_PIPE = None
def ensure_local_pipeline():
    global LOCAL_PIPE
    if LOCAL_PIPE is not None:
        return
    try:
        from transformers import pipeline
        LOCAL_PIPE = pipeline("text-generation", model="distilgpt2", device=-1)
        print("✅ Local pipeline loaded: distilgpt2")
    except Exception as e:
        LOCAL_PIPE = None
        print("⚠️ Failed to load local pipeline:", repr(e))
@app.route("/chat", methods=["POST"])
def chat_api():
    print("🔥 /chat endpoint HIT")

    if hf_client is None:
        return jsonify({"error": "Chat service not configured (HF token missing)."}), 500

    data = request.get_json(silent=True) or {}
    user_msg = str(data.get("message", "")).strip()

    if not user_msg:
        return jsonify({"error": "send JSON with 'message' field"}), 400

    messages = [
        {
            "role": "system",
            "content": (
                "You are an AI assistant for a Smart Grievance Management System.\n\n"
                "Rules:\n"
                "1. Answer ONLY what the user asks.\n"
                "2. Give clear, direct, and user-friendly answers.\n"
                "3. Do NOT repeat the full process unless the user asks.\n"
                "4. Use simple language.\n"
                "5. Use bullet points only when helpful.\n"
                "6. If the question is unclear, ask a short clarification.\n\n"
                "You can answer about:\n"
                "- Complaint submission\n"
                "- Complaint status\n"
                "- Categories and priority\n"
                "- Disaster alerts\n"
                "- Fraud complaints\n"
                "- Admin actions\n"
                "- Voice assistant usage\n\n"
                "Tone: polite, supportive, and concise."
            ),
        },

        {
            "role": "user",
            "content": user_msg,
        },
    ]

    try:
        response = hf_client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=messages,
            max_tokens=200,
            temperature=0.3,
        )

        assistant_reply = response.choices[0].message.content.strip()

        if not assistant_reply:
            return jsonify({"reply": "Sorry, I couldn’t generate a response."})

        return jsonify({"reply": assistant_reply})

    except Exception as e:
        print("[CHAT ERROR]:", repr(e))
        return jsonify({
            "reply": "Sorry, the chatbot is temporarily unavailable. Please try again later."
        }), 500

if __name__ == "__main__":
    print("🟢 Socket.IO server initialized")
    socketio.run(app, host="127.0.0.1", port=5001, debug=False)






