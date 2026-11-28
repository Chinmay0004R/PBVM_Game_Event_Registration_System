import base64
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

from forms import AdminCreateForm, AdminLoginForm, EventForm, PaymentSettingsForm
from models import Admin, Event, PaymentSettings, Registration, Student, db

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _encode_qr_upload(uploaded) -> str | None:
    """Convert an uploaded image FileStorage into a base64 data URI."""
    if not uploaded or not getattr(uploaded, "filename", ""):
        return None
    safe_name = secure_filename(uploaded.filename)
    ext = Path(safe_name).suffix.lower().lstrip(".") or "png"
    mime_ext = "jpeg" if ext == "jpg" else ext
    raw_bytes = uploaded.read()
    if not raw_bytes:
        return None
    b64_data = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:image/{mime_ext};base64,{b64_data}"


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
    all_regs = Registration.query.filter_by(is_deleted=False).all()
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
        ev_regs = [
            r
            for r in ev.registrations
            if not r.is_deleted and r.payment_status != "REJECTED"
        ]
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
        Registration.query.filter_by(is_deleted=False)
        .order_by(Registration.registered_at.desc())
        .limit(8)
        .all()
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
            upi_id=(form.upi_id.data or "").strip() or None,
            upi_payee_name=(form.upi_payee_name.data or "").strip() or None,
            gpay_number=(form.gpay_number.data or "").strip() or None,
            qr_image_data=_encode_qr_upload(form.qr_image.data),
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
        event.upi_id = (form.upi_id.data or "").strip() or None
        event.upi_payee_name = (form.upi_payee_name.data or "").strip() or None
        event.gpay_number = (form.gpay_number.data or "").strip() or None

        if request.form.get("remove_qr") == "1":
            event.qr_image_data = None
        else:
            qr_data = _encode_qr_upload(form.qr_image.data)
            if qr_data:
                event.qr_image_data = qr_data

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
    show_deleted = request.args.get("show_deleted", "").strip() == "1"

    query = Registration.query.join(Student).join(Event).filter(
        Registration.is_deleted == show_deleted
    )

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
    deleted_count = Registration.query.filter_by(is_deleted=True).count()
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
        show_deleted=show_deleted,
        deleted_count=deleted_count,
    )


@admin_bp.route("/event/<int:event_id>/participants")
@login_required
def event_participants(event_id):
    event = db.get_or_404(Event, event_id)
    regs = (
        Registration.query.filter_by(event_id=event.id, is_deleted=False)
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
    total_paid = sum(
        float(r.amount_due)
        for r in regs
        if not r.is_deleted and r.payment_status == "PAID"
    )
    total_pending = sum(
        float(r.amount_due)
        for r in regs
        if not r.is_deleted and r.payment_status == "PENDING"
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
            Registration.query.filter_by(is_deleted=False)
            .join(Student)
            .join(Event)
            .order_by(Event.name.asc(), Student.class_name.asc(), Student.roll_no.asc())
            .all()
        )
    else:
        event = db.get_or_404(Event, event_id)
        event_name = event.name.replace(" ", "_")
        regs = (
            Registration.query.filter_by(event_id=event.id, is_deleted=False)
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
        if settings.qr_image_filename or settings.qr_image_data:
            if settings.qr_image_filename:
                old_path = Path(current_app.static_folder) / settings.qr_image_filename
                try:
                    if old_path.exists():
                        old_path.unlink()
                except OSError:
                    pass
            settings.qr_image_filename = None
            settings.qr_image_data = None
            db.session.commit()
            flash("Uploaded QR removed. Auto-generated dynamic UPI QR will be used.", "info")
        return redirect(url_for("admin.payment_settings"))

    if form.validate_on_submit():
        settings.upi_id = form.upi_id.data.strip()
        settings.upi_payee_name = form.upi_payee_name.data.strip()
        settings.gpay_number = (form.gpay_number.data or "").strip() or None

        qr_data = _encode_qr_upload(form.qr_image.data)
        if qr_data:
            settings.qr_image_data = qr_data
            settings.qr_image_filename = None

        db.session.commit()
        flash("UPI & GPay payment settings updated successfully.", "success")
        return redirect(url_for("admin.payment_settings"))

    return render_template("admin/payment_settings.html", form=form, settings=settings)


@admin_bp.route("/admins", methods=["GET", "POST"])
@login_required
def manage_admins():
    form = AdminCreateForm()
    if form.validate_on_submit():
        username = form.username.data.strip()
        role = form.role.data.strip()
        if role.upper() == "OWNER":
            form.role.errors.append("Only #1 is OWNER. Please choose another role name.")
        elif Admin.query.filter_by(username=username).first():
            form.username.errors.append("This admin username already exists.")
        else:
            new_admin = Admin(username=username, role=role)
            new_admin.set_password(form.password.data)
            db.session.add(new_admin)
            db.session.commit()
            flash(
                f"Admin '{username}' ({role}) created successfully.",
                "success",
            )
            return redirect(url_for("admin.manage_admins"))

    admins = Admin.query.order_by(Admin.id.asc()).all()
    return render_template("admin/admins.html", form=form, admins=admins)


@admin_bp.route("/admins/<int:admin_id>/role", methods=["POST"])
@login_required
def update_admin_role(admin_id):
    if not current_user.is_owner:
        flash("Only the OWNER (#1) can change admin roles.", "danger")
        return redirect(url_for("admin.manage_admins"))

    target = db.get_or_404(Admin, admin_id)
    if target.id == 1:
        flash("Admin #1 (OWNER) role cannot be changed.", "danger")
        return redirect(url_for("admin.manage_admins"))

    new_role = (request.form.get("role") or "").strip()
    if len(new_role) < 2 or len(new_role) > 80:
        flash("Role must be between 2 and 80 characters.", "danger")
        return redirect(url_for("admin.manage_admins"))
    if new_role.upper() == "OWNER":
        flash("Only #1 can have the OWNER role.", "danger")
        return redirect(url_for("admin.manage_admins"))

    target.role = new_role
    db.session.commit()
    flash(f"Updated role for '{target.username}' to '{new_role}'.", "success")
    return redirect(url_for("admin.manage_admins"))


@admin_bp.route("/admins/<int:admin_id>/delete", methods=["POST"])
@login_required
def delete_admin(admin_id):
    if not current_user.is_owner:
        flash("Only the OWNER (#1) can remove admin accounts.", "danger")
        return redirect(url_for("admin.manage_admins"))

    if admin_id == 1:
        flash("Admin #1 (OWNER) cannot be deleted.", "danger")
        return redirect(url_for("admin.manage_admins"))

    if admin_id == current_user.id:
        flash("You cannot delete your own currently logged-in admin account.", "danger")
        return redirect(url_for("admin.manage_admins"))

    target = db.get_or_404(Admin, admin_id)
    if Admin.query.count() <= 1:
        flash("Cannot delete the last remaining admin account.", "danger")
        return redirect(url_for("admin.manage_admins"))

    username = target.username
    db.session.delete(target)
    db.session.commit()
    flash(f"Admin '{username}' removed.", "info")
    return redirect(url_for("admin.manage_admins"))


@admin_bp.route("/registrations/<int:reg_id>/soft-delete", methods=["POST"])
@login_required
def soft_delete_registration(reg_id):
    reg = db.get_or_404(Registration, reg_id)
    if reg.is_deleted:
        flash(f"Registration {reg.registration_code} is already deleted.", "info")
        return redirect(request.referrer or url_for("admin.registrations"))

    is_paid = reg.payment_status == "PAID" and float(reg.amount_due or 0) > 0
    if is_paid and request.form.get("confirm_refund") != "yes":
        flash(
            f"Payment is already completed for {reg.registration_code} (₹{float(reg.amount_due):.0f}). Please confirm refund before deleting.",
            "danger",
        )
        return redirect(request.referrer or url_for("admin.registrations"))

    default_reason = (
        "Cancelled after payment (refund confirmed)"
        if is_paid
        else "Cancelled (payment not done)"
    )
    reason = (request.form.get("delete_reason") or "").strip() or default_reason
    refund_note = (request.form.get("refund_note") or "").strip()
    if is_paid and not refund_note:
        refund_note = f"Refund confirmed by {current_user.username} for ₹{float(reg.amount_due):.0f}"

    reg.is_deleted = True
    reg.deleted_at = datetime.utcnow()
    reg.deleted_by = current_user.id
    reg.delete_reason = reason
    reg.refund_note = refund_note or None
    db.session.commit()

    flash(
        f"Registration {reg.registration_code} ({reg.student.full_name} - {reg.event.name}) moved to Deleted/Cancelled.",
        "warning",
    )
    return redirect(request.referrer or url_for("admin.registrations"))


@admin_bp.route("/registrations/<int:reg_id>/restore", methods=["POST"])
@login_required
def restore_registration(reg_id):
    reg = db.get_or_404(Registration, reg_id)
    reg.is_deleted = False
    reg.deleted_at = None
    reg.deleted_by = None
    db.session.commit()
    flash(
        f"Registration {reg.registration_code} ({reg.student.full_name}) restored.",
        "success",
    )
    return redirect(request.referrer or url_for("admin.registrations"))
