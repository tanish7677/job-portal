# Job Portal Web Application

A Flask web app where **job seekers** search and apply for jobs, **employers** post and manage listings, and an **admin** manages users and jobs.

## Features
- Registration, login/logout (hashed passwords, session auth via Flask-Login)
- Role-based access: Job Seeker, Employer, Admin
- Employers: post / edit / delete jobs, view applicants, accept or reject
- Seekers: search with filters (keyword, location, category, company), paginated results, apply with cover letter, track status
- Admin: delete users and jobs, edit any job
- API integration: `/external` fetches remote jobs from the free Remotive API
- Responsive Bootstrap 5 UI

## Tech Stack
Python 3.10+, Flask, Flask-SQLAlchemy, Flask-Login, SQLite (PostgreSQL via `DATABASE_URL`), HTML/CSS/Bootstrap 5, `requests`.

## Setup
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
flask --app app seed            # creates DB + demo accounts and jobs
python app.py                   # open http://127.0.0.1:5000
```

## Demo accounts (after seeding)
| Role     | Email                   | Password    |
|----------|-------------------------|-------------|
| Admin    | admin@jobportal.com     | admin123    |
| Employer | employer@jobportal.com  | employer123 |
| Seeker   | seeker@jobportal.com    | seeker123   |

## Project Structure
```
app.py            models, routes, auth, CLI seed command
templates/        Jinja2 + Bootstrap pages
static/style.css  custom styles
requirements.txt  dependencies
jobportal.sqlite3 SQLite database (in instance/)
```

## Deployment (Render / Railway)
- Build: `pip install -r requirements.txt`
- Start: `gunicorn app:app`
- Environment variables: `SECRET_KEY` (required), `DATABASE_URL` (optional, for PostgreSQL)

## Notes
Admin accounts cannot self-register; they come from the seed command. For production, add CSRF protection (Flask-WTF) and file upload for resumes.
