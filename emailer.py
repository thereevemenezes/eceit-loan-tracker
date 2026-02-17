# (SMTP function + constants)
import os
import smtplib
from email.message import EmailMessage

ECEHELP_EMAIL = "ecehelp@vt.edu"

def send_ecehelp_email(subject: str, body: str):
    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER")
    pw = os.getenv("SMTP_PASS")
    sender = os.getenv("SMTP_FROM") or user

    if not host or not sender:
        raise RuntimeError("SMTP not configured: set SMTP_HOST and SMTP_FROM (or SMTP_USER).")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ECEHELP_EMAIL
    msg.set_content(body)

    with smtplib.SMTP(host, port) as s:
        s.ehlo()
        s.starttls()
        s.ehlo()
        if user and pw:
            s.login(user, pw)
        s.send_message(msg)
