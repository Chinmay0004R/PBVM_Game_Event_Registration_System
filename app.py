import io
import base64
from datetime import date, time
import qrcode
from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import inspect, text

from config import BASE_DIR, Config
from models import Admin, Event, PaymentSettings, db

login_manager = LoginManager()
login_manager.login_view = "admin.login"
login_manager.login_message = "Please log in to access the admin panel."
login_manager.login_message_category = "warning"

csrf = CSRFProtect()


@login_manager.user_loader
def load_user(admin_id):
    return db.session.get(Admin, int(admin_id))


def generate_upi_qr_base64(upi_id: str, payee_name: str, amount: float, note: str = "TECHREX 2027") -> str:
    """Generate a base64-encoded PNG QR code for a UPI payment URI."""
    uri = f"upi://pay?pa={upi_id}&pn={payee_name}&am={amount:.2f}&cu=INR&tn={note}"
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def ensure_default_upi_qr(app: Flask) -> None:
    """Create a static fallback UPI QR code in static/img/upi_qr.png if missing."""
    qr_path = BASE_DIR / "static" / "img" / "upi_qr.png"
    if not qr_path.exists():
        try:
            uri = f"upi://pay?pa={app.config['UPI_ID']}&pn={app.config['UPI_PAYEE_NAME']}&cu=INR"
            img = qrcode.make(uri)
            img.save(qr_path)
        except OSError:
            # Vercel serverless filesystem is read-only; dynamic QR works in-memory.
            pass


def seed_initial_data(app: Flask) -> None:
    """Create default admin and sample events if the database is empty."""
    if not Admin.query.first():
        admin = Admin(username=app.config["DEFAULT_ADMIN_USERNAME"], role="OWNER")
        admin.set_password(app.config["DEFAULT_ADMIN_PASSWORD"])
        db.session.add(admin)

    if not PaymentSettings.query.first():
        db.session.add(
            PaymentSettings(
                upi_id=app.config["UPI_ID"],
                upi_payee_name=app.config["UPI_PAYEE_NAME"],
            )
        )

    if not Event.query.first():
        sample_events = [
            Event(
                name="Code Debugging & Blind Coding",
                description="Individual programming challenge in C / Python. Fix bugs and solve logic problems within 45 minutes.",
                event_date=date(2027, 2, 10),
                event_time=time(9, 30),
                venue="IT Computer Lab 1",
                is_paid=True,
                fee=100,
                coordinator_name="Prof. S. R. Sawant",
                coordinator_phone="9876543210",
                max_participants=60,
                registration_open=True,
            ),
            Event(
                name="Web Design & UI Challenge",
                description="Design a responsive website in 90 minutes using HTML, CSS, and Bootstrap. Bring your college ID card.",
                event_date=date(2027, 2, 10),
                event_time=time(11, 30),
                venue="IT Computer Lab 2",
                is_paid=True,
                fee=80,
                coordinator_name="Prof. M. V. Kulkarni",
                coordinator_phone="9823456789",
                max_participants=40,
                registration_open=True,
            ),
            Event(
                name="IT Tech Quiz",
                description="Rapid-fire quiz covering AI, Cloud, Cybersecurity, Networking, and Programming fundamentals.",
                event_date=date(2027, 2, 11),
                event_time=time(10, 0),
                venue="Seminar Hall, First Floor",
                is_paid=False,
                fee=0,
                coordinator_name="Prof. P. D. Desai",
                coordinator_phone="9765432109",
                max_participants=80,
                registration_open=True,
            ),
            Event(
                name="Tech Poster Presentation",
                description="Present innovative ideas on Emerging Technologies (AI, IoT, Green Tech). Max 2 participants per poster.",
                event_date=date(2027, 2, 11),
                event_time=time(13, 30),
                venue="Main Auditorium",
                is_paid=False,
                fee=0,
                coordinator_name="Prof. A. K. Naik",
                coordinator_phone="9922334455",
                max_participants=40,
                registration_open=True,
            ),
        ]
        db.session.add_all(sample_events)

    db.session.commit()


def create_app() -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from routes.public import public_bp
    from routes.admin import admin_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(admin_bp)

    @app.context_processor
    def inject_college_info():
        return {
            "college_name": app.config["COLLEGE_NAME"],
            "college_short": app.config["COLLEGE_SHORT"],
            "event_season": app.config["EVENT_SEASON"],
        }

    with app.app_context():
        db.create_all()
        inspector = inspect(db.engine)
        student_cols = {c["name"] for c in inspector.get_columns("student")}
        if "college_name" not in student_cols:
            db.session.execute(
                text("ALTER TABLE student ADD COLUMN college_name VARCHAR(150) NOT NULL DEFAULT ''")
            )
            db.session.commit()
        ps_cols = {c["name"] for c in inspector.get_columns("payment_settings")}
        if "qr_image_data" not in ps_cols:
            db.session.execute(
                text("ALTER TABLE payment_settings ADD COLUMN qr_image_data TEXT")
            )
            db.session.commit()
        ev_cols = {c["name"] for c in inspector.get_columns("event")}
        ev_migrations = {
            "upi_id": "VARCHAR(120)",
            "upi_payee_name": "VARCHAR(120)",
            "gpay_number": "VARCHAR(20)",
            "qr_image_data": "TEXT",
        }
        for col_name, col_type in ev_migrations.items():
            if col_name not in ev_cols:
                db.session.execute(
                    text(f"ALTER TABLE event ADD COLUMN {col_name} {col_type}")
                )
        reg_cols = {c["name"] for c in inspector.get_columns("registration")}
        reg_migrations = {
            "is_deleted": "BOOLEAN NOT NULL DEFAULT FALSE",
            "deleted_at": "TIMESTAMP",
            "deleted_by": "INTEGER",
            "delete_reason": "VARCHAR(255)",
            "refund_note": "VARCHAR(255)",
        }
        for col_name, col_type in reg_migrations.items():
            if col_name not in reg_cols:
                db.session.execute(
                    text(f"ALTER TABLE registration ADD COLUMN {col_name} {col_type}")
                )
        db.session.commit()
        admin_cols = {c["name"] for c in inspector.get_columns("admin")}
        if "role" not in admin_cols:
            db.session.execute(
                text("ALTER TABLE admin ADD COLUMN role VARCHAR(80) NOT NULL DEFAULT 'Coordinator'")
            )
            db.session.commit()
        first_admin = Admin.query.order_by(Admin.id.asc()).first()
        if first_admin and first_admin.role != "OWNER":
            first_admin.role = "OWNER"
            db.session.commit()
        seed_initial_data(app)
        ensure_default_upi_qr(app)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
