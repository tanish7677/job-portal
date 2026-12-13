"""Job Portal - Flask application.

Roles: seeker (search/apply), employer (post/manage jobs), admin (manage users & jobs).
Run:  python app.py      (tables are created automatically)
Seed: flask --app app seed   (creates admin + demo data)
"""
import os
from datetime import datetime
from functools import wraps

import requests
from flask import (Flask, abort, flash, redirect, render_template, request,
                   url_for)
from flask_login import (LoginManager, UserMixin, current_user, login_required,
                         login_user, logout_user)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///jobportal.sqlite3")
db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "warning"

CATEGORIES = ["Software", "Electronics", "Data Science", "Marketing",
              "Sales", "Design", "Finance", "Other"]


# ----------------------------- Models ---------------------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False)  # seeker | employer | admin
    jobs = db.relationship("Job", backref="employer", cascade="all, delete-orphan")
    applications = db.relationship("Application", backref="applicant",
                                   cascade="all, delete-orphan")


class Job(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    company = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    salary = db.Column(db.String(60))
    location = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    employer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    applications = db.relationship("Application", backref="job",
                                   cascade="all, delete-orphan")


class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey("job.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    cover_letter = db.Column(db.Text)
    status = db.Column(db.String(20), default="Pending")  # Pending/Accepted/Rejected
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint("job_id", "user_id"),)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def role_required(*roles):
    """Restrict a view to the given roles."""
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# ----------------------------- Auth -----------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form.get("role", "seeker")
        if role not in ("seeker", "employer"):  # admin cannot self-register
            role = "seeker"
        if not name or not email or len(password) < 6:
            flash("Fill all fields; password needs at least 6 characters.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("Email already registered.", "danger")
        else:
            db.session.add(User(name=name, email=email, role=role,
                                password_hash=generate_password_hash(password)))
            db.session.commit()
            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(email=request.form["email"].strip().lower()).first()
        if user and check_password_hash(user.password_hash, request.form["password"]):
            login_user(user)
            return redirect(request.args.get("next") or url_for("index"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("index"))


# ----------------------------- Public ---------------------------------
@app.route("/")
def index():
    """Home page with job search and filters (keyword, location, category, company)."""
    q = Job.query
    kw = request.args.get("q", "").strip()
    location = request.args.get("location", "").strip()
    category = request.args.get("category", "").strip()
    company = request.args.get("company", "").strip()
    if kw:
        q = q.filter(db.or_(Job.title.ilike(f"%{kw}%"), Job.description.ilike(f"%{kw}%")))
    if location:
        q = q.filter(Job.location.ilike(f"%{location}%"))
    if category:
        q = q.filter(Job.category == category)
    if company:
        q = q.filter(Job.company.ilike(f"%{company}%"))
    page = request.args.get("page", 1, type=int)
    jobs = q.order_by(Job.created_at.desc()).paginate(page=page, per_page=6, error_out=False)
    return render_template("index.html", jobs=jobs, categories=CATEGORIES,
                           args=request.args)


@app.route("/job/<int:job_id>")
def job_detail(job_id):
    job = db.get_or_404(Job, job_id)
    applied = False
    if current_user.is_authenticated and current_user.role == "seeker":
        applied = Application.query.filter_by(job_id=job_id, user_id=current_user.id).first() is not None
    return render_template("job_detail.html", job=job, applied=applied)


@app.route("/external")
def external_jobs():
    """API integration: fetch remote jobs from the free Remotive API."""
    search = request.args.get("q", "python")
    jobs, error = [], None
    try:
        r = requests.get("https://remotive.com/api/remote-jobs",
                         params={"search": search, "limit": 12}, timeout=8)
        r.raise_for_status()
        jobs = r.json().get("jobs", [])
    except requests.RequestException as exc:
        error = f"Could not fetch external jobs: {exc}"
    return render_template("external.html", jobs=jobs, error=error, q=search)


# ----------------------------- Job seeker -----------------------------
@app.route("/apply/<int:job_id>", methods=["POST"])
@role_required("seeker")
def apply(job_id):
    job = db.get_or_404(Job, job_id)
    if Application.query.filter_by(job_id=job.id, user_id=current_user.id).first():
        flash("You already applied to this job.", "info")
    else:
        db.session.add(Application(job_id=job.id, user_id=current_user.id,
                                   cover_letter=request.form.get("cover_letter", "").strip()))
        db.session.commit()
        flash("Application submitted!", "success")
    return redirect(url_for("job_detail", job_id=job.id))


@app.route("/my-applications")
@role_required("seeker")
def my_applications():
    apps = Application.query.filter_by(user_id=current_user.id)\
        .order_by(Application.created_at.desc()).all()
    return render_template("my_applications.html", apps=apps)


# ----------------------------- Employer -------------------------------
@app.route("/employer")
@role_required("employer")
def employer_dashboard():
    jobs = Job.query.filter_by(employer_id=current_user.id)\
        .order_by(Job.created_at.desc()).all()
    return render_template("employer_dashboard.html", jobs=jobs)


def _fill_job(job):
    """Copy form data onto a Job; return False if required fields are missing."""
    f = request.form
    job.title, job.company = f["title"].strip(), f["company"].strip()
    job.description, job.location = f["description"].strip(), f["location"].strip()
    job.salary, job.category = f.get("salary", "").strip(), f["category"]
    return all([job.title, job.company, job.description, job.location])


@app.route("/employer/post", methods=["GET", "POST"])
@role_required("employer")
def post_job():
    if request.method == "POST":
        job = Job(employer_id=current_user.id)
        if _fill_job(job):
            db.session.add(job)
            db.session.commit()
            flash("Job posted.", "success")
            return redirect(url_for("employer_dashboard"))
        flash("Please fill all required fields.", "danger")
    return render_template("job_form.html", job=None, categories=CATEGORIES)


@app.route("/employer/edit/<int:job_id>", methods=["GET", "POST"])
@role_required("employer", "admin")
def edit_job(job_id):
    job = db.get_or_404(Job, job_id)
    if current_user.role != "admin" and job.employer_id != current_user.id:
        abort(403)
    if request.method == "POST":
        if _fill_job(job):
            db.session.commit()
            flash("Job updated.", "success")
            return redirect(url_for("employer_dashboard" if current_user.role == "employer" else "admin_panel"))
        flash("Please fill all required fields.", "danger")
    return render_template("job_form.html", job=job, categories=CATEGORIES)


@app.route("/employer/delete/<int:job_id>", methods=["POST"])
@role_required("employer", "admin")
def delete_job(job_id):
    job = db.get_or_404(Job, job_id)
    if current_user.role != "admin" and job.employer_id != current_user.id:
        abort(403)
    db.session.delete(job)
    db.session.commit()
    flash("Job deleted.", "info")
    return redirect(url_for("employer_dashboard" if current_user.role == "employer" else "admin_panel"))


@app.route("/employer/job/<int:job_id>/applications")
@role_required("employer")
def job_applications(job_id):
    job = db.get_or_404(Job, job_id)
    if job.employer_id != current_user.id:
        abort(403)
    return render_template("job_applications.html", job=job)


@app.route("/employer/application/<int:app_id>/<status>", methods=["POST"])
@role_required("employer")
def set_status(app_id, status):
    application = db.get_or_404(Application, app_id)
    if application.job.employer_id != current_user.id or status not in ("Accepted", "Rejected"):
        abort(403)
    application.status = status
    db.session.commit()
    flash(f"Application {status.lower()}.", "success")
    return redirect(url_for("job_applications", job_id=application.job_id))


# ----------------------------- Admin ----------------------------------
@app.route("/admin")
@role_required("admin")
def admin_panel():
    return render_template("admin.html", users=User.query.order_by(User.id).all(),
                           jobs=Job.query.order_by(Job.created_at.desc()).all())


@app.route("/admin/delete-user/<int:user_id>", methods=["POST"])
@role_required("admin")
def delete_user(user_id):
    user = db.get_or_404(User, user_id)
    if user.role == "admin":
        flash("Cannot delete an admin.", "danger")
    else:
        db.session.delete(user)
        db.session.commit()
        flash("User deleted.", "info")
    return redirect(url_for("admin_panel"))


# ----------------------------- CLI / startup --------------------------
@app.cli.command("seed")
def seed():
    """Create admin + demo employer, seeker and jobs."""
    db.create_all()
    if User.query.first():
        print("Database already has data; skipping.")
        return
    admin = User(name="Admin", email="admin@jobportal.com", role="admin",
                 password_hash=generate_password_hash("admin123"))
    emp = User(name="Acme HR", email="employer@jobportal.com", role="employer",
               password_hash=generate_password_hash("employer123"))
    seeker = User(name="Demo Seeker", email="seeker@jobportal.com", role="seeker",
                  password_hash=generate_password_hash("seeker123"))
    db.session.add_all([admin, emp, seeker])
    db.session.flush()
    demo = [
        ("Python Developer", "Acme Tech", "Build Flask APIs and automation tools.", "₹6-9 LPA", "Delhi", "Software"),
        ("Embedded Systems Intern", "CircuitWorks", "Work on microcontroller firmware and PCB testing.", "₹15,000/month", "Noida", "Electronics"),
        ("Data Analyst", "InsightLabs", "Analyse datasets with Python and SQL; build dashboards.", "₹5-7 LPA", "Gurugram", "Data Science"),
        ("Digital Marketing Executive", "BrandBoost", "Run SEO and social campaigns.", "₹3-4 LPA", "Delhi", "Marketing"),
        ("UI/UX Designer", "PixelCraft", "Design web and mobile interfaces in Figma.", "₹5-8 LPA", "Remote", "Design"),
        ("Network Security Analyst", "SecureNet", "Monitor intrusion alerts and respond to incidents.", "₹7-10 LPA", "Bengaluru", "Software"),
    ]
    for t, c, d, s, l, cat in demo:
        db.session.add(Job(title=t, company=c, description=d, salary=s,
                           location=l, category=cat, employer_id=emp.id))
    db.session.commit()
    print("Seeded. admin@jobportal.com/admin123, employer@jobportal.com/employer123, seeker@jobportal.com/seeker123")


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)
