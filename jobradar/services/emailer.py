import smtplib
from email.message import EmailMessage
from jobradar.config import settings

def send_email(to:str, subject:str, body:str):
    if not all([settings.smtp_host, settings.smtp_username, settings.smtp_password, settings.smtp_from_email]):
        return False
    msg=EmailMessage(); msg["Subject"]=subject; msg["From"]=settings.smtp_from_email; msg["To"]=to; msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as s:
        s.starttls(); s.login(settings.smtp_username, settings.smtp_password); s.send_message(msg)
    return True
