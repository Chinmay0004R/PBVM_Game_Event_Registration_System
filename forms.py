import re
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    TextAreaField,
    TimeField,
)
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, Optional, Regexp


class StudentRegistrationForm(FlaskForm):
    full_name = StringField(
        "Full Name",
        validators=[DataRequired(message="Full name is required."), Length(min=1, max=120)],
    )
    college_name = StringField(
        "College / School Name",
        validators=[
            DataRequired(message="College / School name is required."),
            Length(min=3, max=150, message="Enter full college / school name (min 3 characters)."),
            Regexp(
                r"^(?=.*[A-Za-z])[A-Za-z0-9 .,&'()-]{3,150}$",
                message="Enter a valid college / school name.",
            ),
        ],
    )
    class_name = StringField(
        "Class",
        validators=[
            DataRequired(message="Class is required."),
            Length(min=1, max=50),
            Regexp(
                r"^[A-Za-z0-9 .-]{1,50}$",
                message="Enter a valid class (e.g. 11th, FYBSc, TYBCA).",
            ),
        ],
    )
    mobile = StringField(
        "Mobile Number",
        validators=[
            DataRequired(message="Mobile number is required."),
            Regexp(r"^[6-9]\d{9}$", message="Enter a valid 10-digit Indian mobile number."),
        ],
    )
    email = StringField(
        "Email Address",
        validators=[
            DataRequired(message="Email is required."),
            Regexp(
                r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                message="Enter a valid email address.",
            ),
            Length(max=120),
        ],
    )
    gender = SelectField(
        "Gender",
        choices=[
            ("", "-- Select Gender --"),
            ("Male", "Male"),
            ("Female", "Female"),
            ("Other", "Other"),
        ],
        validators=[DataRequired(message="Please select gender.")],
    )


class PaymentSubmissionForm(FlaskForm):
    payment_mode = SelectField(
        "Payment Mode",
        choices=[
            ("UPI", "UPI (QR / GPay / PhonePe / Paytm)"),
            ("Online", "Online Bank Transfer"),
            ("Cash", "Cash (Pay to Coordinator)"),
        ],
        validators=[DataRequired()],
    )
    transaction_id = StringField(
        "UPI / Transaction Reference ID",
        validators=[Optional(), Length(min=4, max=100)],
    )


class CheckStatusForm(FlaskForm):
    mobile = StringField(
        "Registered Mobile Number",
        validators=[
            DataRequired(message="Please enter your mobile number."),
            Regexp(r"^[6-9]\d{9}$", message="Enter a valid 10-digit mobile number."),
        ],
    )


class AdminLoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=80)])
    password = PasswordField("Password", validators=[DataRequired()])


class EventForm(FlaskForm):
    name = StringField(
        "Event / Game Name",
        validators=[DataRequired(), Length(min=2, max=120)],
    )
    description = TextAreaField("Rules & Description", validators=[Optional()])
    event_date = DateField("Event Date", validators=[DataRequired()], format="%Y-%m-%d")
    event_time = TimeField("Event Time", validators=[DataRequired()], format="%H:%M")
    venue = StringField("Venue", validators=[DataRequired(), Length(max=150)])
    is_paid = BooleanField("Paid Event?")
    fee = DecimalField(
        "Entry Fee (₹)",
        validators=[Optional(), NumberRange(min=0, message="Fee cannot be negative.")],
        default=0,
        places=2,
    )
    coordinator_name = StringField(
        "Coordinator Name",
        validators=[DataRequired(), Length(max=120)],
    )
    coordinator_phone = StringField(
        "Coordinator Phone",
        validators=[
            DataRequired(),
            Regexp(r"^[6-9]\d{9}$", message="Enter a valid 10-digit mobile number."),
        ],
    )
    max_participants = IntegerField(
        "Max Participants (leave blank for unlimited)",
        validators=[Optional(), NumberRange(min=1, message="Must be at least 1.")],
    )
    registration_open = BooleanField("Registration Open", default=True)
    upi_id = StringField(
        "Event UPI ID (Optional — leave blank to use default)",
        validators=[Optional(), Length(max=120)],
    )
    upi_payee_name = StringField(
        "Event Payee Name (Optional)",
        validators=[Optional(), Length(max=120)],
    )
    gpay_number = StringField(
        "Event GPay / PhonePe Number (Optional)",
        validators=[
            Optional(),
            Regexp(r"^[6-9]\d{9}$", message="Enter a valid 10-digit mobile number."),
        ],
    )
    qr_image = FileField(
        "Event Custom QR Image (Optional)",
        validators=[
            Optional(),
            FileAllowed(["png", "jpg", "jpeg", "webp"], "Only PNG, JPG, JPEG, or WEBP images are allowed."),
        ],
    )


class AdminCreateForm(FlaskForm):
    username = StringField(
        "New Admin Username",
        validators=[DataRequired(), Length(min=3, max=80)],
    )
    role = StringField(
        "Role",
        validators=[DataRequired(message="Role is required."), Length(min=2, max=80)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=6, message="Password must be at least 6 characters.")],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )


class PaymentSettingsForm(FlaskForm):
    upi_id = StringField(
        "UPI ID",
        validators=[DataRequired(message="UPI ID is required."), Length(max=120)],
    )
    upi_payee_name = StringField(
        "Payee / Display Name",
        validators=[DataRequired(message="Payee name is required."), Length(max=120)],
    )
    gpay_number = StringField(
        "GPay / PhonePe Number (Optional)",
        validators=[
            Optional(),
            Regexp(r"^[6-9]\d{9}$", message="Enter a valid 10-digit mobile number."),
        ],
    )
    qr_image = FileField(
        "Upload Custom UPI QR Image (PNG / JPG / WEBP)",
        validators=[
            Optional(),
            FileAllowed(["png", "jpg", "jpeg", "webp"], "Only PNG, JPG, JPEG, or WEBP images are allowed."),
        ],
    )
