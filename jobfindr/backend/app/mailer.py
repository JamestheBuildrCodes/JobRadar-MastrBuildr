import logging
import smtplib
from email.message import EmailMessage
from .config import settings

log = logging.getLogger("app.mail")

class Mailer:
    def send(self, to: str, subject: str, text: str) -> None: raise NotImplementedError

class ConsoleMailer(Mailer):
    def send(self, to, subject, text):
        log.info("EMAIL (console backend, development only) to=%s subject=%s\n%s", to, subject, text)

class MemoryMailer(Mailer):
    outbox: list[dict] = []
    def send(self, to, subject, text):
        MemoryMailer.outbox.append({"to": to, "subject": subject, "text": text})

class SMTPMailer(Mailer):
    def send(self, to, subject, text):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = settings.mail_from, to, subject
        msg.set_content(text)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)

def get_mailer() -> Mailer:
    return {"smtp": SMTPMailer, "memory": MemoryMailer}.get(settings.mail_backend, ConsoleMailer)()
