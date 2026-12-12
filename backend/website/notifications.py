import logging
import os
import re
from datetime import datetime, timedelta

from flask import current_app

from website.extensions import db
from website.models import Applicant, AuditAction, AuditLog, Company
from website.password_reset import frontend_url
from website import system_email_utils
from website.system_email_utils import run_after_response

_ADDRESS = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
_LOAN_TYPES = {"salary_advance": "salary advance", "personal": "personal loan"}


def hr_recipients(application, applicant):
    """Who is told about a new application: the HR staff accounts of the applicant's company plus the HR address(es)
    on the company record, each address once. Personal applicants have no employer, so the shared HR mailbox from
    the server .env (HR_EMAIL) is told instead of the Personal company's own address (that one is the fallback when
    HR_EMAIL is not set). Suspended staff and the applicant themselves are left out."""
    found = {}

    def add(address):
        address = (address or "").strip()
        if _ADDRESS.match(address):
            found.setdefault(address.lower(), address)

    for staff in Applicant.query.filter_by(role="hr", applicant_type=application.company).all():
        if staff.applicant_status != "suspended":
            add(staff.email)

    company = Company.query.filter_by(code=application.company).first()
    addresses = company.hr_email if company and company.hr_email else ""
    if application.company == "personal" and (os.getenv("HR_EMAIL") or "").strip():
        addresses = os.getenv("HR_EMAIL")
    for address in re.split(r"[,;\s]+", addresses):
        add(address)

    found.pop((applicant.email or "").strip().lower(), None)
    return list(found.values())


def finance_recipients(application, applicant):
    """Finance reviews the loans of HR staff, so when an HR user applies the company's active finance staff are told
    too (never the applicant themselves)."""
    if applicant.role != "hr":
        return []
    own = (applicant.email or "").strip().lower()
    staff = Applicant.query.filter_by(role="finance", applicant_type=application.company).all()
    return [s.email.strip() for s in staff
            if s.applicant_status != "suspended" and _ADDRESS.match((s.email or "").strip()) and s.email.strip().lower() != own]


def team_recipients(applicant, already):
    """A company with no finance staff has nobody to review its HR users' loans, so Leocap's own team (the HR_EMAIL
    mailbox from the server .env, whose people use the admin portal) is told instead. Never the applicant, and no
    address that is already getting the HR notice."""
    if applicant.role != "hr":
        return []
    skip = {(applicant.email or "").strip().lower(), *(a.lower() for a in already)}
    found = {}
    for address in re.split(r"[,;\s]+", os.getenv("HR_EMAIL") or ""):
        if _ADDRESS.match(address) and address.lower() not in skip:
            found.setdefault(address.lower(), address)
    return list(found.values())


def owner_addresses():
    """The OWNER_EMAIL setting in the server .env: one address, or several separated by commas; empty when it is not set."""
    found = {}
    for address in re.split(r"[,;\s]+", os.getenv("OWNER_EMAIL") or ""):
        if _ADDRESS.match(address):
            found.setdefault(address.lower(), address)
    return list(found.values())


def owner_recipients(applicant, already):
    """The owner is copied on every new application at owner_addresses(). Nothing is sent when it is not set. Never the applicant,
    and no address that is already getting a notice."""
    skip = {(applicant.email or "").strip().lower(), *(a.lower() for a in already)}
    return [address for address in owner_addresses() if address.lower() not in skip]


def _deliver(kind, messages, mask_address=False):
    """Send (address, subject, body, application_id[, kind]) messages one after another once the answer has been sent
    (the mail host limits how fast it takes mail), each with its audit row. Nothing here can delay or fail the answer to
    the request that asked for it; a problem is only logged."""
    def _run():
        for address, subject, body, application_id, *own_kind in messages:
            what = own_kind[0] if own_kind else kind
            ok, error = system_email_utils.send_audited(
                address, subject, body, purpose=what, entity_type="Application", entity_id=application_id, mask=mask_address)
            if not ok:
                logging.error("%s email to %s failed: %s", what, address, error)

    run_after_response(_run)


def notify_hr_of_application(application, applicant):
    """Email HR about a new loan application. It runs after the application has been saved and can never get in its
    way: sending happens after the answer has been sent and any problem is only logged."""
    try:
        recipients = hr_recipients(application, applicant)
        finance = finance_recipients(application, applicant)
        team = [] if finance else team_recipients(applicant, recipients)
        owner = owner_recipients(applicant, recipients + finance + team)
        if not recipients and not finance and not team:
            # Not an error, but worth a trace: nobody was told (for example the only HR address is the applicant's own).
            db.session.add(AuditLog(
                action=AuditAction.CREATE,
                description="No HR notice sent for a new application: nobody to notify",
                status="failure",
                error_message="No HR address for this company (or the only one is the applicant's own).",
                actor_id="system", actor_role="system",
                entity_type="Application", entity_id=application.id,
                new_values={"company": application.company},
            ))
            db.session.commit()
            if not owner:
                return  # with an owner address set, the owner is still told below

        company = Company.query.filter_by(code=application.company).first()
        company_name = company.name if company else application.company
        loan_type = _LOAN_TYPES.get(application.loan_type, "loan")
        applied_at = (application.created_at or datetime.utcnow()) + timedelta(hours=3)  # East Africa Time
        subject = f"New loan application: {applicant.name} ({company_name})"
        body = (
            "Hello,\n\n"
            f"{applicant.name} from {company_name} has applied for a {loan_type}.\n\n"
            f"Amount applied: KES {float(application.amount_applied):,.2f}\n"
            f"Applied on: {applied_at.strftime('%d %b %Y, %H:%M')} EAT\n\n"
            "Open the application in the HR portal to review it:\n"
            f"{frontend_url()}/hr/applications/pending/{application.id}\n\n"
            "Leocap Invest"
        )
        messages = [(r, subject, body, application.id) for r in recipients]
        if finance:
            finance_body = body.replace("in the HR portal", "in the finance portal").replace(
                f"/hr/applications/pending/{application.id}", f"/finance/applications/pending/{application.id}")
            messages += [(r, subject, finance_body, application.id, "finance about an HR loan application") for r in finance]
        if team:
            team_body = body.replace("in the HR portal", "in the admin portal").replace(
                f"/hr/applications/pending/{application.id}", f"/admin/applications/{application.id}").replace(
                "has applied for", "(an HR user, and the company has no finance staff to review it) has applied for")
            messages += [(r, subject, team_body, application.id, "Leocap about an HR loan application") for r in team]
        if owner:
            owner_body = body.replace("in the HR portal", "in the admin portal").replace(
                f"/hr/applications/pending/{application.id}", f"/admin/applications/{application.id}")
            messages += [(r, subject, owner_body, application.id, "the owner about a new application") for r in owner]
        _deliver("HR about a new application", messages)
    except Exception:
        logging.exception("Could not notify HR about application %s", application.id)


def _repaid_message(application):
    """(address, subject, body) telling the borrower their loan is fully repaid, or None if they have no usable address."""
    applicant = Applicant.query.get(application.applicant_id)
    address = ((applicant.email if applicant else "") or "").strip()
    if not _ADDRESS.match(address):
        return None
    loan_type = _LOAN_TYPES.get(application.loan_type, "loan")
    paid_at = datetime.utcnow() + timedelta(hours=3)  # East Africa Time
    body = (
        f"Dear {applicant.name},\n\n"
        f"Your {loan_type} of KES {float(application.amount_applied):,.2f} with Leocap Invest has been fully repaid. "
        "Thank you.\n\n"
        f"Loan reference: {application.id[:8].upper()}\n"
        f"Total repaid: KES {float(application.repayment_amount):,.2f}\n"
        f"Marked as paid: {paid_at.strftime('%d %b %Y, %H:%M')} EAT\n\n"
        f"You can sign in to see your account, or apply again, at {frontend_url()}\n\n"
        "Leocap Invest"
    )
    return address, "Your loan has been fully repaid", body, application.id


# Where a borrower can reach us (the same details the statement PDF and the website carry)
CONTACT_LINE = "+254 722 221 502 or +254 721 834 959, or by email at info@leocapinvest.co.ke"


def notify_penalty(application, amount, description, when, balance):
    """Email the borrower that a penalty was added to their loan: how much, why, when, and what is now owed. Call it after
    the penalty has been saved. Sent after the answer, like the other borrower emails, so a mail problem never fails the
    action; it is only logged. Returns True when an email was queued (False: the borrower has no usable address)."""
    try:
        applicant = Applicant.query.get(application.applicant_id)
        address = ((applicant.email if applicant else "") or "").strip()
        if not _ADDRESS.match(address):
            return False
        loan_type = _LOAN_TYPES.get(application.loan_type, "loan")
        body = (
            f"Dear {applicant.name},\n\n"
            f"A penalty of KES {float(amount):,.2f} has been added to your {loan_type} with Leocap Invest.\n\n"
            f"Reason: {description}\n"
            f"Date of the penalty: {when.strftime('%d %b %Y')}\n"
            f"Loan reference: {application.id[:8].upper()}\n"
            f"Amount now owed on this loan: KES {float(balance):,.2f}\n\n"
            f"If you think this penalty was added by mistake, please contact us on {CONTACT_LINE}.\n\n"
            f"You can sign in to see your account at {frontend_url()}\n\n"
            "Leocap Invest"
        )
        _deliver("a borrower: a penalty added to their loan",
                 [(address, "A penalty has been added to your loan", body, application.id)], mask_address=True)
        return True
    except Exception:
        logging.exception("Could not send the penalty email for application %s", application.id)
        return False


def notify_loans_repaid(applications):
    """Email each borrower that their loan is fully repaid. Call it after the paid status has been saved, with only the
    loans that were marked paid by this action. The messages are written here and sent one after another by a single
    background thread (a whole company can be marked paid at once, and the mail host limits how fast it takes mail), so
    a mail problem never blocks or fails the action; it is only logged."""
    try:
        messages = []
        for application in applications:
            try:
                message = _repaid_message(application)
                if message:
                    messages.append(message)
            except Exception:
                logging.exception("Could not write the repaid email for application %s", application.id)
        if not messages:
            return

        _deliver("a borrower: loan fully repaid", messages, mask_address=True)
    except Exception:
        logging.exception("Could not send the repaid emails")

