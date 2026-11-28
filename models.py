from datetime import datetime
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


class Admin(UserMixin, db.Model):
    __tablename__ = "admin"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(80), nullable=False, default="Coordinator")

    verified_registrations = db.relationship(
        "Registration",
        back_populates="verifier",
        foreign_keys="Registration.verified_by",
    )

    @property
    def is_owner(self) -> bool:
        return self.id == 1 or (self.role or "").strip().upper() == "OWNER"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<Admin {self.username}>"


class Event(db.Model):
    __tablename__ = "event"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    event_date = db.Column(db.Date, nullable=False)
    event_time = db.Column(db.Time, nullable=False)
    venue = db.Column(db.String(150), nullable=False)
    is_paid = db.Column(db.Boolean, default=False, nullable=False)
    fee = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    coordinator_name = db.Column(db.String(120), nullable=False)
    coordinator_phone = db.Column(db.String(20), nullable=False)
    max_participants = db.Column(db.Integer, nullable=True)
    registration_open = db.Column(db.Boolean, default=True, nullable=False)
    upi_id = db.Column(db.String(120), nullable=True)
    upi_payee_name = db.Column(db.String(120), nullable=True)
    gpay_number = db.Column(db.String(20), nullable=True)
    qr_image_data = db.Column(db.Text, nullable=True)

    registrations = db.relationship(
        "Registration",
        back_populates="event",
        cascade="all, delete-orphan",
    )

    @property
    def active_registrations_count(self) -> int:
        return sum(
            1
            for r in self.registrations
            if not r.is_deleted and r.payment_status != "REJECTED"
        )

    @property
    def is_full(self) -> bool:
        if self.max_participants is None or self.max_participants <= 0:
            return False
        return self.active_registrations_count >= self.max_participants

    @property
    def spots_left(self):
        if self.max_participants is None or self.max_participants <= 0:
            return None
        return max(0, self.max_participants - self.active_registrations_count)

    @property
    def is_available(self) -> bool:
        return self.registration_open and not self.is_full

    def __repr__(self) -> str:
        return f"<Event {self.name}>"


class Student(db.Model):
    __tablename__ = "student"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    college_name = db.Column(db.String(150), nullable=False, default="")
    class_name = db.Column(db.String(50), nullable=False)
    roll_no = db.Column(db.String(30), nullable=True, default="")
    mobile = db.Column(db.String(15), nullable=False, index=True)
    email = db.Column(db.String(120), nullable=False)
    gender = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    registrations = db.relationship(
        "Registration",
        back_populates="student",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Student {self.full_name} ({self.mobile})>"


class Registration(db.Model):
    __tablename__ = "registration"
    __table_args__ = (
        db.UniqueConstraint("student_id", "event_id", name="uq_student_event"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("event.id"), nullable=False)
    amount_due = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    payment_status = db.Column(db.String(20), default="NOT_REQUIRED", nullable=False)
    payment_mode = db.Column(db.String(20), nullable=True)
    transaction_id = db.Column(db.String(100), nullable=True)
    paid_on = db.Column(db.DateTime, nullable=True)
    verified_by = db.Column(db.Integer, db.ForeignKey("admin.id"), nullable=True)
    registered_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    deleted_at = db.Column(db.DateTime, nullable=True)
    deleted_by = db.Column(db.Integer, db.ForeignKey("admin.id"), nullable=True)
    delete_reason = db.Column(db.String(255), nullable=True)
    refund_note = db.Column(db.String(255), nullable=True)

    student = db.relationship("Student", back_populates="registrations")
    event = db.relationship("Event", back_populates="registrations")
    verifier = db.relationship(
        "Admin",
        back_populates="verified_registrations",
        foreign_keys=[verified_by],
    )
    deleter = db.relationship(
        "Admin",
        foreign_keys=[deleted_by],
    )

    @property
    def registration_code(self) -> str:
        return f"PBVM-{self.id:04d}"

    def __repr__(self) -> str:
        return f"<Registration {self.id} student={self.student_id} event={self.event_id}>"


class PaymentSettings(db.Model):
    __tablename__ = "payment_settings"

    id = db.Column(db.Integer, primary_key=True)
    upi_id = db.Column(db.String(120), nullable=False, default="pbvm.techrex@upi")
    upi_payee_name = db.Column(db.String(120), nullable=False, default="PBVM TECHREX 2027")
    gpay_number = db.Column(db.String(20), nullable=True)
    qr_image_filename = db.Column(db.String(255), nullable=True)
    qr_image_data = db.Column(db.Text, nullable=True)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    def __repr__(self) -> str:
        return f"<PaymentSettings {self.upi_id}>"
