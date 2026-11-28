from datetime import datetime
from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from forms import CheckStatusForm, PaymentSubmissionForm, StudentRegistrationForm
from models import Event, PaymentSettings, Registration, Student, db

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def index():
    events = (
        Event.query.filter_by(registration_open=True)
        .order_by(Event.event_date.asc(), Event.event_time.asc())
        .all()
    )
    return render_template("index.html", events=events)


@public_bp.route("/register", methods=["GET", "POST"])
def register():
    form = StudentRegistrationForm()
    events = (
        Event.query.filter_by(registration_open=True)
        .order_by(Event.event_date.asc(), Event.event_time.asc())
        .all()
    )

    preselected_id = request.args.get("event_id", type=int)
    selected_ids = [preselected_id] if preselected_id else []

    if request.method == "POST":
        raw_ids = request.form.getlist("event_ids")
        selected_ids = [int(x) for x in raw_ids if x.isdigit()]

        if form.validate_on_submit():
            if not selected_ids:
                flash("Please select at least one event to register.", "danger")
                return render_template(
                    "register.html",
                    form=form,
                    events=events,
                    selected_ids=selected_ids,
                )

            mobile = form.mobile.data.strip()
            student = Student.query.filter_by(mobile=mobile).first()
            if student:
                student.full_name = form.full_name.data.strip()
                student.college_name = form.college_name.data.strip()
                student.class_name = form.class_name.data.strip()
                student.roll_no = form.roll_no.data.strip()
                student.email = form.email.data.strip().lower()
                student.gender = form.gender.data
            else:
                student = Student(
                    full_name=form.full_name.data.strip(),
                    college_name=form.college_name.data.strip(),
                    class_name=form.class_name.data.strip(),
                    roll_no=form.roll_no.data.strip(),
                    mobile=mobile,
                    email=form.email.data.strip().lower(),
                    gender=form.gender.data,
                )
                db.session.add(student)
                db.session.flush()

            created_regs = []
            skipped_events = []

            for eid in selected_ids:
                event = db.session.get(Event, eid)
                if not event or not event.registration_open:
                    skipped_events.append(f"Event #{eid} is closed")
                    continue
                if event.is_full:
                    skipped_events.append(f"{event.name} (seats full)")
                    continue

                existing = Registration.query.filter_by(
                    student_id=student.id, event_id=event.id
                ).first()
                is_paid = bool(event.is_paid and float(event.fee or 0) > 0)
                if existing and not existing.is_deleted:
                    skipped_events.append(f"{event.name} (already registered)")
                    continue
                elif existing and existing.is_deleted:
                    existing.is_deleted = False
                    existing.deleted_at = None
                    existing.deleted_by = None
                    existing.delete_reason = None
                    existing.refund_note = None
                    existing.amount_due = event.fee if is_paid else 0
                    existing.payment_status = "PENDING" if is_paid else "NOT_REQUIRED"
                    existing.payment_mode = None
                    existing.transaction_id = None
                    existing.paid_on = None
                    existing.verified_by = None
                    existing.registered_at = datetime.utcnow()
                    created_regs.append(existing)
                    continue

                reg = Registration(
                    student_id=student.id,
                    event_id=event.id,
                    amount_due=event.fee if is_paid else 0,
                    payment_status="PENDING" if is_paid else "NOT_REQUIRED",
                )
                db.session.add(reg)
                created_regs.append(reg)

            if not created_regs:
                db.session.rollback()
                msg = "No new registrations were created."
                if skipped_events:
                    msg += " Skipped: " + ", ".join(skipped_events) + "."
                flash(msg, "warning")
                return render_template(
                    "register.html",
                    form=form,
                    events=events,
                    selected_ids=selected_ids,
                )

            db.session.commit()

            if skipped_events:
                flash(
                    "Note: Some events were skipped: " + ", ".join(skipped_events),
                    "warning",
                )

            session["last_reg_ids"] = [r.id for r in created_regs]
            has_pending_paid = any(
                r.payment_status == "PENDING" and float(r.amount_due) > 0
                for r in created_regs
            )
            if has_pending_paid:
                return redirect(url_for("public.payment", student_id=student.id))

            flash("Registration confirmed! Your free event(s) are booked.", "success")
            return redirect(url_for("public.success", reg_id=created_regs[0].id))

    return render_template(
        "register.html",
        form=form,
        events=events,
        selected_ids=selected_ids,
    )


@public_bp.route("/payment/<int:student_id>", methods=["GET", "POST"])
def payment(student_id):
    from app import generate_upi_qr_base64

    student = db.get_or_404(Student, student_id)
    pending_regs = (
        Registration.query.filter_by(
            student_id=student.id, payment_status="PENDING", is_deleted=False
        )
        .filter(Registration.amount_due > 0)
        .order_by(Registration.id.asc())
        .all()
    )

    if not pending_regs:
        flash("No pending payments found for this student.", "info")
        return redirect(url_for("public.check_status", mobile=student.mobile))

    unsubmitted_regs = [r for r in pending_regs if not (r.transaction_id or "").strip()]
    submitted_regs = [r for r in pending_regs if (r.transaction_id or "").strip()]

    if not unsubmitted_regs:
        session["last_reg_ids"] = [r.id for r in submitted_regs]
        return redirect(url_for("public.success", reg_id=submitted_regs[0].id))

    if request.method == "POST":
        mode = (request.form.get("payment_mode") or "UPI").strip()
        txn_id = (request.form.get("transaction_id") or "").strip()
        raw_reg_ids = (request.form.get("group_reg_ids") or "").strip()
        target_ids = [int(x) for x in raw_reg_ids.split(",") if x.strip().isdigit()]

        target_regs = [r for r in unsubmitted_regs if r.id in target_ids]
        if not target_regs:
            flash("Invalid payment group submitted. Please try again.", "danger")
            return redirect(url_for("public.payment", student_id=student.id))

        if mode in ("UPI", "Online") and len(txn_id) < 4:
            flash(
                "Please enter a valid UPI / Transaction Reference ID (at least 4 characters).",
                "danger",
            )
            return redirect(url_for("public.payment", student_id=student.id))

        for r in target_regs:
            r.payment_mode = mode
            r.transaction_id = txn_id if txn_id else "CASH-AT-COUNTER"
            r.paid_on = datetime.utcnow()
        db.session.commit()

        remaining = [r for r in unsubmitted_regs if r.id not in target_ids]
        if remaining:
            ev_names = ", ".join(r.event.name for r in target_regs)
            flash(
                f"Payment submitted for {ev_names}! Please complete the remaining payment(s) below.",
                "success",
            )
            return redirect(url_for("public.payment", student_id=student.id))

        all_paid_or_submitted = Registration.query.filter_by(
            student_id=student.id
        ).order_by(Registration.id.asc()).all()
        session["last_reg_ids"] = [r.id for r in all_paid_or_submitted]
        flash(
            "All payment details submitted! Admin will verify your transaction shortly.",
            "success",
        )
        return redirect(url_for("public.success", reg_id=pending_regs[0].id))

    settings = PaymentSettings.query.first()
    default_upi_id = settings.upi_id if settings else current_app.config["UPI_ID"]
    default_upi_payee = (
        settings.upi_payee_name if settings else current_app.config["UPI_PAYEE_NAME"]
    )
    default_gpay = settings.gpay_number if settings else None
    default_custom_qr = None
    if settings and settings.qr_image_data:
        default_custom_qr = settings.qr_image_data
    elif settings and settings.qr_image_filename:
        default_custom_qr = url_for("static", filename=settings.qr_image_filename)

    grouped_map = {}
    for r in unsubmitted_regs:
        ev = r.event
        ev_upi = (ev.upi_id or "").strip() or default_upi_id
        ev_payee = (ev.upi_payee_name or "").strip() or default_upi_payee
        ev_gpay = (ev.gpay_number or "").strip() or default_gpay
        if ev.qr_image_data:
            ev_qr = ev.qr_image_data
        elif (ev.upi_id or "").strip() and (ev.upi_id or "").strip() != default_upi_id:
            ev_qr = None
        else:
            ev_qr = default_custom_qr

        key = (ev_upi, ev_payee, ev_gpay or "", ev_qr or "")
        if key not in grouped_map:
            grouped_map[key] = {
                "upi_id": ev_upi,
                "upi_payee": ev_payee,
                "gpay_number": ev_gpay,
                "custom_qr_url": ev_qr,
                "regs": [],
                "subtotal": 0.0,
            }
        grouped_map[key]["regs"].append(r)
        grouped_map[key]["subtotal"] += float(r.amount_due)

    payment_groups = []
    for idx, grp in enumerate(grouped_map.values(), start=1):
        grp["index"] = idx
        grp["reg_ids_csv"] = ",".join(str(r.id) for r in grp["regs"])
        grp["qr_b64"] = generate_upi_qr_base64(
            upi_id=grp["upi_id"],
            payee_name=grp["upi_payee"],
            amount=grp["subtotal"],
            note=f"TECHREX-{student.roll_no}",
        )
        payment_groups.append(grp)

    total_amount = sum(g["subtotal"] for g in payment_groups)
    form = PaymentSubmissionForm()

    return render_template(
        "payment.html",
        student=student,
        pending_regs=unsubmitted_regs,
        submitted_regs=submitted_regs,
        payment_groups=payment_groups,
        total_amount=total_amount,
        form=form,
    )


@public_bp.route("/success/<int:reg_id>")
def success(reg_id):
    primary_reg = db.get_or_404(Registration, reg_id)
    student = primary_reg.student

    last_ids = session.get("last_reg_ids") or []
    if last_ids:
        regs = (
            Registration.query.filter(
                Registration.id.in_(last_ids),
                Registration.student_id == student.id,
            )
            .order_by(Registration.id.asc())
            .all()
        )
    else:
        regs = [primary_reg]

    if not regs:
        regs = [primary_reg]

    total_amount = sum(float(r.amount_due) for r in regs)
    return render_template(
        "success.html",
        primary_reg=primary_reg,
        student=student,
        registrations=regs,
        total_amount=total_amount,
    )


@public_bp.route("/check-status", methods=["GET", "POST"])
def check_status():
    form = CheckStatusForm()
    student = None
    registrations = []
    searched = False

    mobile_param = request.args.get("mobile", "").strip()
    if request.method == "GET" and mobile_param:
        form.mobile.data = mobile_param
        searched = True
        student = Student.query.filter_by(mobile=mobile_param).first()
    elif form.validate_on_submit():
        searched = True
        student = Student.query.filter_by(mobile=form.mobile.data.strip()).first()

    if student:
        registrations = (
            Registration.query.filter_by(student_id=student.id, is_deleted=False)
            .order_by(Registration.registered_at.desc())
            .all()
        )

    has_unsubmitted_payment = any(
        r.payment_status == "PENDING" and not r.transaction_id for r in registrations
    )

    return render_template(
        "check_status.html",
        form=form,
        student=student,
        registrations=registrations,
        searched=searched,
        has_unsubmitted_payment=has_unsubmitted_payment,
    )
