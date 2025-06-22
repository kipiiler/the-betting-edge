from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail
from app.config.setting import settings
import os

def load_and_render_template(template_name: str, **context) -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    template_path = os.path.join(base_dir, '..', '..', 'templates', 'email', template_name)

    try:
        with open(template_path, 'r', encoding='utf-8') as f:
            template_string = f.read()
        return template_string.format(**context)
    except FileNotFoundError:
        print(f"ERROR: Email template not found at {template_path}")
        raise
    except KeyError as e:
        print(f"ERROR: Missing context variable {e} for template {template_name}")
        raise

class MailService:
    def __init__(self):
        self.api_key = settings.SENDGRID_API_KEY
        if not self.api_key or self.api_key == "YOUR_SENDGRID_API_KEY_HERE":
            print("WARNING: SendGrid API key is not set. Emails will not be sent.")
            self.client = None
        else:
            self.client = SendGridAPIClient(self.api_key)
        self.sender_email = settings.MAIL_FROM_EMAIL

    def send_verification_email(self, to_email: str, username: str, verification_link: str):
        if not self.client:
            print(f"Skipping email to {to_email} due to missing API key. Link: {verification_link}")
            return
        
        subject = "[Husky Hold'em] - Please Verify Your Email"
        try:
            html_content = load_and_render_template(
                "verification_email.html",
                username=username,
                verification_link=verification_link
            )
        except (FileNotFoundError, KeyError):
            raise Exception("Failed to prepare verification email due to a template error.")
        
        message = Mail(
            from_email=self.sender_email,
            to_emails=to_email,
            subject=subject,
            html_content=html_content
        )

        try:
            response = self.client.send(message)
            print(f"Verification email sent to {to_email}, status code: {response.status_code}")
            return response
        except Exception as e:
            print(f"Error sending verification email to {to_email}: {e}")
            raise
