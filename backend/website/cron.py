import logging
import os
from hmac import compare_digest

from flask import Blueprint, jsonify, request
from website.models import Application, Applicant, StatementEntry
from website import db
from datetime import datetime
from website.system_email_utils import send_audited

cron_bp = Blueprint('cron', __name__, url_prefix='/api/cron')

# The 10% late-payment charge is in the loan terms only for loans applied for on or after this date (UTC), so only those
# are charged it. Older loans were accepted under terms without it and keep the 15% collection fee alone.
try:
    LATE_CHARGE_FROM = datetime.strptime(os.getenv("LATE_CHARGE_FROM", "2026-10-26"), "%Y-%m-%d")  # the demo sets 2000-01-01
except ValueError:
    LATE_CHARGE_FROM = datetime(2026, 10, 26)
LATE_CHARGE_MEMO = "Late Payment Charge"  # the statement line the charge is recorded under

def _alert_ended_notices():
    """Once per demand notice: when its period has run out and the loan still owes money, tell the owner (his phone and OWNER_EMAIL) in one
    message for all such loans. The borrower is never emailed from here. A loan's history row says the owner was told, so the next day's run
    skips it; the row is written only if a message really went out, so a failed send is tried again tomorrow. Returns how many loans were reported."""
    from sqlalchemy import or_
    from website.application import add_history_note, demand_notice, latest_history, _balance_owed
    from website.notifications import owner_addresses
    from website.owner_alert import notify_notice_ended
    from website.password_reset import frontend_url

    items = []
    loans = Application.query.filter(or_(Application.loan_status == 'defaulted', Application.repayment_status == 'escalated'),
                                     Application.repayment_status != 'paid').all()
    for loan in loans:
        notice = demand_notice(loan)
        if not notice or not notice['ended']:
            continue
        issued = datetime.fromisoformat(notice['issued_at'])
        told = latest_history(loan, 'demand_notice', 'period_ended')
        owed = _balance_owed(loan)
        if (told is not None and told >= issued) or owed <= 0:
            continue
        borrower = Applicant.query.get(loan.applicant_id)
        items.append({'id': loan.id, 'loan': loan, 'name': borrower.name if borrower else 'A borrower', 'balance': owed, 'issued': issued,
                      'deadline': datetime.fromisoformat(notice['deadline']),
                      'emailed_at': datetime.fromisoformat(notice['emailed_at']) if notice['emailed_at'] else None})
    if not items:
        return 0

    told_by_phone = notify_notice_ended(items)
    told_by_email = False
    rows = ''.join(
        f"<li><b>{i['name']}</b>: KES {i['balance']:,.2f} still owed. Notice issued {i['issued']:%d %b}, ended {i['deadline']:%d %b} "
        f"({'emailed to the borrower on ' + format(i['emailed_at'], '%d %b') if i['emailed_at'] else 'not emailed to the borrower'}). "
        f"<a href=\"{frontend_url()}/admin/applications/{i['id']}\">Open the loan</a></li>" for i in items)
    body = (f"The demand notice period has ended with money still owed on {len(items)} loan{'s' if len(items) != 1 else ''}:<br/><ul>{rows}</ul>"
            f"Open a loan to decide: reinstate it on a new date, write it off, or take it further.")
    for address in owner_addresses():
        ok, _ = send_audited(address, "Demand notice period ended", body, html=True, purpose="an ended demand notice alert", mask=False)
        told_by_email = told_by_email or ok
    if not (told_by_phone or told_by_email):
        return 0
    for item in items:
        add_history_note(item['loan'], 'demand_notice', 'period_ended', 'system (daily check)', 'system', 'Leocap Invest',
                         'The demand notice period ended with the loan still unpaid: the owner was told.')
    db.session.commit()
    return len(items)


@cron_bp.route('/reminders', methods=['POST', 'GET'])
def run_reminders():
    # Only the scheduled job may run this: it sends the CRON_SECRET (X-Cron-Secret header or ?key=)
    secret = os.getenv("CRON_SECRET", "")
    if not secret:
        return jsonify({"error": "CRON_SECRET is not configured"}), 503
    sent = request.headers.get("X-Cron-Secret") or request.args.get("key", "")
    if not compare_digest(sent.encode(), secret.encode()):
        return jsonify({"error": "Unauthorized"}), 401

    apps = Application.query.filter(Application.loan_status == 'disbursed', Application.repayment_status.in_(['unpaid', 'partially_paid'])).all()
    
    now = datetime.utcnow()
    count_sent = 0
    count_delinquent = 0
    
    for app in apps:
        if not app.due_date:
            continue
            
        days_diff = (app.due_date.date() - now.date()).days
        applicant = Applicant.query.get(app.applicant_id)
        if not applicant:
            continue
            
        subject = None
        body = None
        # The charge is added once per loan: one the owner returned to unpaid (application.py, undo_delinquent) that lapses again
        # is not charged a second time, and its reminder does not threaten one. Only the day-7 and day-8 branches read this.
        late_terms = days_diff <= -7 and bool(app.created_at and app.created_at >= LATE_CHARGE_FROM) and \
            StatementEntry.query.filter_by(application_id=app.id, memo=LATE_CHARGE_MEMO).first() is None
        
        # 1 week to due date
        if days_diff == 7:
            subject = "Reminder: Loan Due in 7 Days"
            body = f"Dear {applicant.name},<br/>Your loan (ID: {app.id}) is due in 7 days on {app.due_date.strftime('%Y-%m-%d')}."
        
        # 3 days to due date
        elif days_diff == 3:
            subject = "Reminder: Loan Due in 3 Days"
            body = f"Dear {applicant.name},<br/>Your loan (ID: {app.id}) is due in 3 days on {app.due_date.strftime('%Y-%m-%d')}."
            
        # Due date reminder
        elif days_diff == 0:
            subject = "URGENT: Loan Due Today"
            body = f"Dear {applicant.name},<br/>Your loan (ID: {app.id}) is due TODAY."
            
        # 7 days over due
        elif days_diff == -7:
            subject = "OVERDUE: Loan is 7 Days Late"
            body = f"Dear {applicant.name},<br/>Your loan (ID: {app.id}) is 7 days overdue. Please make a payment immediately to avoid {'a collection fee and a late-payment charge' if late_terms else 'collection fees'}."
            
        # 8th day -> delinquent. The 10% late-payment charge (only loans on the terms that have it) is charged now, on the balance owed;
        # the loan's repayment amount stays the contract total. The 15% collection fee is NOT charged here: it follows the demand notice,
        # so it is charged when an admin escalates the loan (application.py, escalate).
        elif days_diff <= -8 and app.repayment_status != 'delinquent':
            from decimal import Decimal
            from website.application import update_repayment_status  # application.py imports this module, so not at the top
            outstanding = Decimal(app.outstanding_balance) if app.outstanding_balance else Decimal(app.repayment_amount)
            late_charge = round(outstanding * Decimal('0.10'), 2) if late_terms else Decimal('0') # 10% late-payment charge
            app.outstanding_balance = str(round(outstanding + late_charge, 2))
            update_repayment_status(
                app, 'delinquent', "system (daily check)", "system", "Leocap Invest", commit=False,
                notes=f"Marked delinquent by the daily check: more than 7 days past the due date of {app.due_date:%d %b %Y}." + (f" Late-payment charge of KES {late_charge:,.2f} added." if late_charge else ""))

            subject = "NOTICE OF DELINQUENCY"
            applied = f" A late-payment charge of KES {late_charge:,.2f} has been applied." if late_charge else ""
            body = (f"Dear {applicant.name},<br/>Your loan (ID: {app.id}) has been marked as DELINQUENT.{applied} "
                    f"Your outstanding balance is KES {Decimal(app.outstanding_balance):,.2f}.<br/>"
                    f"Please pay immediately. A collection fee is added if a demand notice has to be issued.")

            if late_charge:
                db.session.add(StatementEntry(
                    applicant_id=app.applicant_id,
                    application_id=app.id,
                    memo=LATE_CHARGE_MEMO,
                    debit=late_charge,
                    credit=Decimal(0),
                    balance=Decimal(app.outstanding_balance),
                    date=datetime.utcnow()
                ))
            count_delinquent += 1

        if subject and body:
            try:
                ok, _ = send_audited(applicant.email, subject, body, html=True, purpose="a delinquency notice" if "DELINQUENCY" in subject else "a repayment reminder",
                                     entity_type="Application", entity_id=app.id, mask=True)
                if ok:
                    count_sent += 1
            except Exception:
                pass
                
    db.session.commit()
    try:  # a problem here must never undo or hide the reminders above
        notices_ended = _alert_ended_notices()
    except Exception:
        db.session.rollback()
        logging.exception("Could not check the demand notice periods")
        notices_ended = 0
    return jsonify({
        "message": "Cron execution complete", 
        "emails_sent": count_sent, 
        "delinquent_marked": count_delinquent,
        "demand_notices_ended": notices_ended
    }), 200
