# CivicFix AI – MySQL Server edition (No XAMPP)

This project does not require XAMPP. It connects Flask directly to a separately installed MySQL Server using SQLAlchemy and PyMySQL.

## 1. Install MySQL without XAMPP
1. Download and install **MySQL Community Server** for Windows from the official MySQL downloads page: https://dev.mysql.com/downloads/mysql/
2. During setup, configure MySQL as a Windows service and remember the MySQL root password.
3. Start the MySQL80 service from Windows Services if it is not already running.
4. Optional: install MySQL Workbench to run SQL scripts and inspect tables. Workbench is a database GUI; the MySQL Server is the actual database engine.

## 2. Create the CivicFix database and application user
Open MySQL Workbench, connect to your local server as root, open `database_setup.sql`, and execute it.
Change `ChangeThisPassword` in the SQL script to a strong password before executing.

Alternatively, open MySQL Command Line Client and run the SQL statements in `database_setup.sql`.

## 3. Set up Python
Install Python 3.10 or newer. Open this folder in VS Code and run in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env`:
- Set a long random `SECRET_KEY`.
- Set the `DATABASE_URL` password to the password you chose in `database_setup.sql`.
- Set the admin email.
- Generate and set the admin password hash as described below.

The URL format is:
`mysql+pymysql://MYSQL_USER:MYSQL_PASSWORD@127.0.0.1:3306/civicfix_ai?charset=utf8mb4`

If your MySQL password contains characters such as `@`, `:`, `/`, `#` or `%`, URL-encode the password or use a simpler strong password for this local project account.

## 4. Set admin password hash
With the virtual environment active, run:

```powershell
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('Choose-A-Strong-Admin-Password'))"
```

Copy the generated output into `ADMIN_PASSWORD_HASH` in `.env`. Use the same admin email as `ADMIN_EMAIL`. Admin accounts are configured privately and are not available through citizen registration.

## 5. Run the application
Make sure the MySQL Server service is running, then:

```powershell
python app.py
```

Open http://127.0.0.1:5000

The first app start creates the `user` and `complaint` tables in the MySQL database automatically.

## 6. Features
- Citizen registration and email/password login.
- Passwords stored as secure hashes, not plain text.
- Separate admin login.
- Citizen complaint submission with image upload.
- Citizen can see only their own complaint history.
- Admin can see all complaints, sorted by priority, and update status.
- Optional YOLOv8 adapter.

## 7. YOLOv8 model note
Place a pothole-trained weights file at `models/best_pothole.pt` or update `POTHOLE_MODEL_PATH`. The project does not include pretrained pothole weights. Generic COCO `yolov8n.pt` weights should not be represented as a pothole detector. Until suitable weights are configured, complaints are stored and marked for manual AI review.

The example severity heuristic uses bounding-box area as a rough prototype signal only. It is not a physical measurement of pothole depth or a definitive road-safety assessment.

## 8. Important
- Do not commit `.env`, database passwords, or model weights to a public GitHub repository.
- This is a local college-project starter. Before public deployment, add CSRF protection, login rate limiting, secure cookie settings, audit logging, and production secret management.
- Keep the MySQL Server running while using the Flask application.
