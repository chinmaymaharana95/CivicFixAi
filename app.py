
import os
import uuid
import hashlib
from datetime import datetime
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

load_dotenv()

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv(
    "SECRET_KEY", "replace-this-secret-before-use"
)

app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://civicfix_user:ChangeThisPassword@127.0.0.1:3306/civicfix_ai?charset=utf8mb4"
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

app.config["UPLOAD_FOLDER"] = os.path.join(
    app.root_path, "static", "uploads", "original"
)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

db = SQLAlchemy(app)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

def valid_image(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )
# -------------------- DATABASE MODELS --------------------

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class Complaint(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    complaint_code = db.Column(db.String(24), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)

    description = db.Column(db.Text, nullable=False)
    location = db.Column(db.String(255), nullable=False)

    image_filename = db.Column(db.String(255), nullable=False)
    result_filename = db.Column(db.String(255))

    detection_count = db.Column(db.Integer, default=0, nullable=False)
    confidence = db.Column(db.Float, default=0, nullable=False)
    severity = db.Column(db.String(30), default="Needs review", nullable=False)
    priority_score = db.Column(db.Integer, default=0, nullable=False)

    status = db.Column(db.String(50), default="Submitted", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # OpenStreetMap coordinates
    latitude = db.Column(db.Numeric(10, 7), nullable=True)
    longitude = db.Column(db.Numeric(10, 7), nullable=True)

    # SHA-256 duplicate image fingerprint
    image_hash = db.Column(db.String(64), nullable=True, index=True)

    user = db.relationship("User", backref=db.backref("complaints", lazy=True))


# -------------------- AUTHENTICATION --------------------

def citizen_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in first.", "warning")
            return redirect(url_for("citizen_login"))
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper



# -------------------- SMART PRIORITY CALCULATION --------------------

def calculate_priority(complaint):
    """
    Calculate a weighted pothole priority score from 0 to 100.

    Weights:
    Severity       = 50%
    Detection count = 20%
    Confidence      = 10%
    Complaint age   = 20%
    """

    # 1. Severity score
    severity_values = {
        "High": 100,
        "Medium": 70,
        "Low": 35,
        "Needs review": 0
    }

    severity_score = severity_values.get(
        complaint.severity, 0
    )

    # 2. Detection count score
    # Five or more detected potholes receives the maximum score.
    detection_score = min(
        (complaint.detection_count or 0) / 5,
        1
    ) * 100

    # 3. YOLO confidence score
    confidence_score = min(
        max(complaint.confidence or 0, 0),
        1
    ) * 100

    # 4. Complaint age score
    now = datetime.utcnow()
    created = complaint.created_at or now

    age_hours = max(
        (now - created).total_seconds() / 3600,
        0
    )

    # Maximum age contribution after 72 hours.
    age_score = min(age_hours / 72, 1) * 100

    # Weighted total
    total_score = (
        severity_score * 0.50
        + detection_score * 0.20
        + confidence_score * 0.10
        + age_score * 0.20
    )

    # Manual review complaints remain P4.
    if complaint.severity == "Needs review":
        priority = "P4"
        priority_label = "Manual Review"

    elif total_score >= 75:
        priority = "P1"
        priority_label = "Critical"

    elif total_score >= 50:
        priority = "P2"
        priority_label = "High"

    elif total_score >= 25:
        priority = "P3"
        priority_label = "Normal"

    else:
        priority = "P4"
        priority_label = "Low"

    return {
        "score": round(total_score, 2),
        "priority": priority,
        "label": priority_label,
        "severity_score": round(severity_score, 2),
        "detection_score": round(detection_score, 2),
        "confidence_score": round(confidence_score, 2),
        "age_score": round(age_score, 2),
        "age_hours": round(age_hours, 1)
    }



# -------------------- HOME --------------------

@app.route("/")
def home():
    return render_template("index.html")


# -------------------- CITIZEN REGISTER --------------------

@app.route("/citizen/register", methods=["GET", "POST"])
def citizen_register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")


        if not name or "@" not in email or len(password) < 8:
            flash(
                "Enter your name, a valid email and a password of at least 8 characters.",
                "danger"
            )
            return redirect(url_for("citizen_register"))

        if User.query.filter_by(email=email).first():
            flash("This email is already registered. Please sign in.", "warning")
            return redirect(url_for("citizen_login"))

        user = User(
            name=name,
            email=email,
            password_hash=generate_password_hash(password)
        )

        db.session.add(user)
        db.session.commit()

        session.clear()
        session["user_id"] = user.id
        session["user_name"] = user.name
        session["user_email"] = user.email

        return redirect(url_for("citizen_dashboard"))

    return render_template("register.html")


# -------------------- CITIZEN LOGIN --------------------

@app.route("/citizen/login", methods=["GET", "POST"])
def citizen_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if not user or not check_password_hash(user.password_hash, password):
            flash("Incorrect email or password.", "danger")
            return redirect(url_for("citizen_login"))

        session.clear()
        session["user_id"] = user.id
        session["user_name"] = user.name
        session["user_email"] = user.email

        return redirect(url_for("citizen_dashboard"))

    return render_template("citizen_login.html")


# -------------------- CITIZEN DASHBOARD --------------------

@app.route("/citizen/dashboard")
@citizen_required
def citizen_dashboard():
    reports = (
        Complaint.query.filter_by(user_id=session["user_id"])
        .order_by(Complaint.created_at.desc())
        .all()
    )

    return render_template("citizen_dashboard.html", complaints=reports)


# -------------------- NEW COMPLAINT --------------------

@app.route("/citizen/complaint/new", methods=["GET", "POST"])
@citizen_required
def new_complaint():

    if request.method == "POST":

        image = request.files.get("image")
        location = request.form.get("location", "").strip()
        description = request.form.get("description", "").strip()

        # Coordinates will be supplied by the map form
        latitude = request.form.get("latitude", type=float)
        longitude = request.form.get("longitude", type=float)

        if not image or not image.filename or not valid_image(image.filename):
            flash("Choose a JPG, JPEG, PNG or WEBP image.", "danger")
            return redirect(url_for("new_complaint"))

        if not location or not description:
            flash("Location and description are required.", "danger")
            return redirect(url_for("new_complaint"))

        # Validate coordinates if supplied
        if latitude is not None and not -90 <= latitude <= 90:
            flash("Invalid latitude.", "danger")
            return redirect(url_for("new_complaint"))

        if longitude is not None and not -180 <= longitude <= 180:
            flash("Invalid longitude.", "danger")
            return redirect(url_for("new_complaint"))

        # Save uploaded image
        filename = f"{uuid.uuid4().hex}_{secure_filename(image.filename)}"
        saved_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)

        image.save(saved_path)

        # -------- DUPLICATE IMAGE CHECK --------

        try:
            with open(saved_path, "rb") as image_file:
                image_hash = hashlib.sha256(
                    image_file.read()
                ).hexdigest()

            existing_complaint = Complaint.query.filter_by(
                image_hash=image_hash
            ).first()

            if existing_complaint:
                os.remove(saved_path)

                flash(
                    f"This exact image was already submitted. "
                    f"Existing complaint: {existing_complaint.complaint_code}",
                    "warning"
                )

                return redirect(url_for("new_complaint"))

        except Exception:
            if os.path.exists(saved_path):
                os.remove(saved_path)
            raise

        # -------- YOLO IMAGE DETECTION --------

        from ai.detection import analyse_image
        result = analyse_image(saved_path)

        # Reject blurry images
        if result.get("image_blurry", False):
            if os.path.exists(saved_path):
                os.remove(saved_path)

            flash(
                 "Your image is blurry. Please upload a clearer photo.",
                    "warning"
            )
            return redirect(url_for("new_complaint"))
        if result.get("model_available") and result.get("detection_count", 0) == 0:
            if os.path.exists(saved_path):
                os.remove(saved_path)

            flash("No pothole detected! Please upload a clear photo containing a pothole.", "danger")
            return redirect(url_for("new_complaint"))

        code = "CFAI-" + uuid.uuid4().hex[:8].upper()

        complaint = Complaint(
            complaint_code=code,
            user_id=session["user_id"],
            description=description,
            location=location,
            image_filename=filename,
            image_hash=image_hash,
            latitude=latitude,
            longitude=longitude,
            result_filename=result.get("result_filename"),
            detection_count=result.get("detection_count", 0),
            confidence=result.get("confidence", 0.0),
            severity=result.get("severity", "Needs review"),
            priority_score=result.get("priority_score", 0),
            status=(
                "Submitted"
                if result.get("model_available")
                else "Submitted - AI review pending"
            )
        )

        db.session.add(complaint)
        db.session.commit()

        flash(
            f"Complaint submitted successfully. Reference: {code}",
            "success"
        )

        return redirect(url_for("citizen_dashboard"))

    return render_template("new_complaint.html")


# -------------------- ADMIN LOGIN --------------------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
        admin_hash = os.getenv("ADMIN_PASSWORD_HASH", "")

        if (
            admin_email
            and admin_hash
            and email == admin_email
            and check_password_hash(admin_hash, password)
        ):
            session.clear()
            session["is_admin"] = True
            session["admin_email"] = email

            return redirect(url_for("admin_dashboard"))

        flash("Invalid admin credentials. Check your .env settings.", "danger")

    return render_template("admin_login.html")


# -------------------- ADMIN DASHBOARD --------------------


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():

    reports = Complaint.query.all()

    # Calculate priority dynamically for every complaint.
    priority_info = {}

    for report in reports:
        priority_info[report.id] = calculate_priority(report)

    # Sort: P1 first, then P2, P3 and P4.
    priority_order = {
        "P1": 1,
        "P2": 2,
        "P3": 3,
        "P4": 4
    }

    reports.sort(
        key=lambda report: (
            priority_order[priority_info[report.id]["priority"]],
            -priority_info[report.id]["score"],
            report.created_at
        )
    )

    total = len(reports)

    resolved = sum(
        1 for report in reports
        if report.status == "Resolved"
    )

    open_count = total - resolved

    # Priority counts
    p1_count = sum(
        1 for report in reports
        if priority_info[report.id]["priority"] == "P1"
    )

    p2_count = sum(
        1 for report in reports
        if priority_info[report.id]["priority"] == "P2"
    )

    p3_count = sum(
        1 for report in reports
        if priority_info[report.id]["priority"] == "P3"
    )

    p4_count = sum(
        1 for report in reports
        if priority_info[report.id]["priority"] == "P4"
    )

    return render_template(
        "admin_dashboard.html",
        complaints=reports,
        priority_info=priority_info,
        total=total,
        open_count=open_count,
        resolved=resolved,
        p1_count=p1_count,
        p2_count=p2_count,
        p3_count=p3_count,
        p4_count=p4_count
    )



# -------------------- UPDATE COMPLAINT STATUS --------------------

@app.route("/admin/complaint/<int:complaint_id>/status", methods=["POST"])
@admin_required
def update_status(complaint_id):

    report = Complaint.query.get_or_404(complaint_id)
    status = request.form.get("status", "")

    if status not in {
        "Submitted", "Under Review", "In Progress", "Resolved"
    }:
        flash("Invalid status.", "danger")

    else:
        report.status = status
        db.session.commit()
        flash("Complaint status updated.", "success")

    return redirect(url_for("admin_dashboard"))


# -------------------- LOGOUT --------------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# -------------------- FILE SIZE ERROR --------------------

@app.errorhandler(413)
def file_too_large(_error):
    flash("Image too large. Maximum size is 8 MB.", "danger")
    return redirect(request.referrer or url_for("home"))


# -------------------- DATABASE INITIALIZATION --------------------

with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true"
    )
