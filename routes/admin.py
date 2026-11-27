import io
from datetime import datetime
from pathlib import Path
from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from werkzeug.utils import secure_filename

from forms import AdminLoginForm, EventForm, PaymentSettingsForm
from models import Admin, Event, PaymentSettings, Registration, Student, db

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))

    form = AdminLoginForm()
    if form.validate_on_submit():
        admin = Admin.query.filter_by(username=form.username.data.strip()).first()
        if admin and admin.check_password(form.password.data):
            login_user(admin)
            flash("Welcome back, Admin!", "success")
            next_page = request.args.get("next")
            return redirect(next_page or url_for("admin.dashboard"))
        flash("Invalid username or password.", "danger")

    return render_template("admin/login.html", form=form)


@admin_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("admin.login"))


@admin_bp.route("/dashboard")
@login_required
def dashboard():
    total_students = Student.query.count()
    total_events = Event.query.count()
    all_regs = Registration.query.all()
    total_registrations = len(all_regs)

    total_paid_amount = sum(
        float(r.amount_due) for r in all_regs if r.payment_status == "PAID"
    )
    total_pending_amount = sum(
        float(r.amount_due) for r in all_regs if r.payment_status == "PENDING"
    )
    pending_verification_count = sum(
        1 for r in all_regs if r.payment_status == "PENDING"
    )

    events = Event.query.order_by(Event.event_date.asc()).all()
    event_stats = []
    for ev in events:
        ev_regs = [r for r in ev.registrations if r.payment_status != "REJECTED"]
        paid_amt = sum(
            float(r.amount_due) for r in ev_regs if r.payment_status == "PAID"
        )
        pending_amt = sum(
            float(r.amount_due) for r in ev_regs if r.payment_status == "PENDING"
        )
        event_stats.append(
            {
                "event": ev,
                "count": len(ev_regs),
                "paid_amount": paid_amt,
                "pending_amount": pending_amt,
            }
        )

    recent_regs = (
        Registration.query.order_by(Registration.registered_at.desc()).limit(8).all()
    )

    return render_template(
        "admin/dashboard.html",
        total_students=total_students,
        total_events=total_events,
        total_registrations=total_registrations,
        total_paid_amount=total_paid_amount,
        total_pending_amount=total_pending_amount,
        pending_verification_count=pending_verification_count,
        event_stats=event_stats,
        recent_regs=recent_regs,
    )


@admin_bp.route("/events")
@login_required
def events():
    all_events = Event.query.order_by(Event.event_date.asc(), Event.event_time.asc()).all()
    return render_template("admin/events.html", events=all_events)


@admin_bp.route("/events/add", methods=["GET", "POST"])
@login_required
def add_event():
    form = EventForm()
    if form.validate_on_submit():
        is_paid = bool(form.is_paid.data)
        fee = form.fee.data if (is_paid and form.fee.data) else 0
        if is_paid and float(fee) <= 0:
            form.fee.errors.append("Paid events must have a fee greater than 0.")
            return render_template("admin/event_form.html", form=form, action="Add")

        event = Event(
            name=form.name.data.strip(),
            description=(form.description.data or "").strip(),
            event_date=form.event_date.data,
            event_time=form.event_time.data,
            venue=form.venue.data.strip(),
            is_paid=is_paid,
            fee=fee,
            coordinator_name=form.coordinator_name.data.strip(),
            coordinator_phone=form.coordinator_phone.data.strip(),
            max_participants=form.max_participants.data,
            registration_open=bool(form.registration_open.data),
        )
        db.session.add(event)
        db.session.commit()
        flash(f"Event '{event.name}' added successfully.", "success")
        return redirect(url_for("admin.events"))

    return render_template("admin/event_form.html", form=form, action="Add")


@admin_bp.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@login_required
def edit_event(event_id):
    event = db.get_or_404(Event, event_id)
    form = EventForm(obj=event)

    if form.validate_on_submit():
        is_paid = bool(form.is_paid.data)
        fee = form.fee.data if (is_paid and form.fee.data) else 0
        if is_paid and float(fee) <= 0:
            form.fee.errors.append("Paid events must have a fee greater than 0.")
            return render_template(
                "admin/event_form.html", form=form, action="Edit", event=event
            )

        event.name = form.name.data.strip()
        event.description = (form.description.data or "").strip()
        event.event_date = form.event_date.data
        event.event_time = form.event_time.data
        event.venue = form.venue.data.strip()
        event.is_paid = is_paid
        event.fee = fee
        event.coordinator_name = form.coordinator_name.data.strip()
        event.coordinator_phone = form.coordinator_phone.data.strip()
        event.max_participants = form.max_participants.data
        event.registration_open = bool(form.registration_open.data)

        db.session.commit()
        flash(f"Event '{event.name}' updated.", "success")
        return redirect(url_for("admin.events"))

    return render_template(
        "admin/event_form.html", form=form, action="Edit", event=event
    )


@admin_bp.route("/events/<int:event_id>/delete", methods=["POST"])
@login_required
def delete_event(event_id):
    event = db.get_or_404(Event, event_id)
    mode = request.form.get("mode", "toggle")

    if mode == "delete":
        name = event.name
        db.session.delete(event)
        db.session.commit()
        flash(f"Event '{name}' and its registrations were deleted.", "info")
    else:
        event.registration_open = not event.registration_open
        db.session.commit()
        state = "opened" if event.registration_open else "closed"
        flash(f"Registration for '{event.name}' {state}.", "success")

    return redirect(url_for("admin.events"))


@admin_bp.route("/registrations")
@login_required
def registrations():
    event_id = request.args.get("event_id", type=int)
    class_name = request.args.get("class_name", "").strip()
    payment_status = request.args.get("payment_status", "").strip()
    search_q = request.args.get("q", "").strip()

    query = Registration.query.join(Student).join(Event)

    if event_id:
        query = query.filter(Registration.event_id == event_id)
    if class_name:
        query = query.filter(Student.class_name == class_name)
    if payment_status:
        query = query.filter(Registration.payment_status == payment_status)
    if search_q:
        like_q = f"%{search_q}%"
        query = query.filter(
            db.or_(
                Student.full_name.ilike(like_q),
                Student.mobile.ilike(like_q),
                Student.roll_no.ilike(like_q),
                Registration.transaction_id.ilike(like_q),
            )
        )

    regs = query.order_by(Registration.registered_at.desc()).all()
    events_list = Event.query.order_by(Event.name.asc()).all()
    classes_list = [
        c[0]
        for c in db.session.query(Student.class_name).distinct().order_by(Student.class_name).all()
    ]

    return render_template(
        "admin/registrations.html",
        registrations=regs,
        events=events_list,
        classes=classes_list,
        selected_event_id=event_id,
        selected_class=class_name,
        selected_status=payment_status,
        search_q=search_q,
    )


@admin_bp.route("/event/<int:event_id>/participants")
@login_required
def event_participants(event_id):
    event = db.get_or_404(Event, event_id)
    regs = (
        Registration.query.filter_by(event_id=event.id)
        .join(Student)
        .order_by(Student.class_name.asc(), Student.roll_no.asc())
        .all()
    )
    return render_template("admin/participants.html", event=event, registrations=regs)


@admin_bp.route("/students/<int:student_id>")
@login_required
def student_detail(student_id):
    student = db.get_or_404(Student, student_id)
    regs = (
        Registration.query.filter_by(student_id=student.id)
        .order_by(Registration.registered_at.desc())
        .all()
    )
    total_paid = sum(float(r.amount_due) for r in regs if r.payment_status == "PAID")
    total_pending = sum(
        float(r.amount_due) for r in regs if r.payment_status == "PENDING"
    )
    return render_template(
        "admin/student_detail.html",
        student=student,
        registrations=regs,
        total_paid=total_paid,
        total_pending=total_pending,
    )


@admin_bp.route("/payment/<int:reg_id>/verify", methods=["POST"])
@login_required
def verify_payment(reg_id):
    reg = db.get_or_404(Registration, reg_id)
    new_status = request.form.get("status", "").upper()

    if new_status not in ("PAID", "REJECTED", "PENDING"):
        flash("Invalid payment status.", "danger")
        return redirect(request.referrer or url_for("admin.registrations"))

    reg.payment_status = new_status
    reg.verified_by = current_user.id
    if new_status == "PAID" and not reg.paid_on:
        reg.paid_on = datetime.utcnow()
    db.session.commit()

    flash(
        f"Registration {reg.registration_code} ({reg.student.full_name} - {reg.event.name}) marked as {new_status}.",
        "success" if new_status == "PAID" else "warning",
    )
    return redirect(request.referrer or url_for("admin.registrations"))


@admin_bp.route("/export/<int:event_id>")
@login_required
def export_excel(event_id):
    if event_id == 0:
        event_name = "All_Events"
        regs = (
            Registration.query.join(Student)
            .join(Event)
            .order_by(Event.name.asc(), Student.class_name.asc(), Student.roll_no.asc())
            .all()
        )
    else:
        event = db.get_or_404(Event, event_id)
        event_name = event.name.replace(" ", "_")
        regs = (
            Registration.query.filter_by(event_id=event.id)
            .join(Student)
            .order_by(Student.class_name.asc(), Student.roll_no.asc())
            .all()
        )

    wb = Workbook()
    ws = wb.active
    ws.title = "Registrations"

    headers = [
        "Reg ID",
        "Student Name",
        "College / School",
        "Class",
        "Roll No",
        "Gender",
        "Mobile",
        "Email",
        "Event",
        "Fee (INR)",
        "Payment Status",
        "Payment Mode",
        "Transaction ID",
        "Registered At",
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r in regs:
        ws.append(
            [
                r.registration_code,
                r.student.full_name,
                r.student.college_name or "-",
                r.student.class_name,
                r.student.roll_no,
                r.student.gender,
                r.student.mobile,
                r.student.email,
                r.event.name,
                float(r.amount_due),
                r.payment_status,
                r.payment_mode or "-",
                r.transaction_id or "-",
                r.registered_at.strftime("%Y-%m-%d %H:%M"),
            ]
        )

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 35)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"PBVM_Registrations_{event_name}.xlsx"
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@admin_bp.route("/payment-settings", methods=["GET", "POST"])
@login_required
def payment_settings():
    settings = PaymentSettings.query.first()
    if not settings:
        settings = PaymentSettings(
            upi_id=current_app.config["UPI_ID"],
            upi_payee_name=current_app.config["UPI_PAYEE_NAME"],
        )
        db.session.add(settings)
        db.session.commit()

    form = PaymentSettingsForm(obj=settings)

    if request.method == "POST" and request.form.get("action") == "remove_qr":
        if settings.qr_image_filename:
            old_path = Path(current_app.static_folder) / settings.qr_image_filename
            if old_path.exists():
                old_path.unlink()
            settings.qr_image_filename = None
            db.session.commit()
            flash("Uploaded QR removed. Auto-generated dynamic UPI QR will be used.", "info")
        return redirect(url_for("admin.payment_settings"))

    if form.validate_on_submit():
        settings.upi_id = form.upi_id.data.strip()
        settings.upi_payee_name = form.upi_payee_name.data.strip()
        settings.gpay_number = (form.gpay_number.data or "").strip() or None

        uploaded = form.qr_image.data
        if uploaded and getattr(uploaded, "filename", ""):
            safe_name = secure_filename(uploaded.filename)
            ext = Path(safe_name).suffix.lower() or ".png"
            upload_dir = Path(current_app.static_folder) / "img" / "uploads"
            upload_dir.mkdir(parents=True, exist_ok=True)
            target_filename = f"upi_qr_custom{ext}"
            target_path = upload_dir / target_filename

            # Remove previous custom QR if extension changed
            if settings.qr_image_filename:
                prev_path = Path(current_app.static_folder) / settings.qr_image_filename
                if prev_path.exists() and prev_path != target_path:
                    prev_path.unlink()

            uploaded.save(target_path)
            settings.qr_image_filename = f"img/uploads/{target_filename}"

        db.session.commit()
        flash("UPI & GPay payment settings updated successfully.", "success")
        return redirect(url_for("admin.payment_settings"))

    return render_template("admin/payment_settings.html", form=form, settings=settings)
