"""Email service for sending verification and notification emails."""

import logging

import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from app.config import settings

logger = logging.getLogger(__name__)


class EmailService:
    """Async email sender using SMTP."""

    async def send_email(self, to: str, subject: str, html_body: str) -> bool:
        """Send an email via SMTP.

        Args:
            to: Recipient email address.
            subject: Email subject line.
            html_body: HTML content of the email body.

        Returns:
            True on success, False on failure.
        """
        if not settings.smtp_host:
            logger.warning(
                "SMTP not configured — skipping email to %s. Set SMTP_HOST, SMTP_PORT, etc. in .env to send verification emails.",
                to,
            )
            return False

        message = MIMEMultipart("alternative")
        message["From"] = settings.smtp_from or settings.smtp_user
        message["To"] = to
        message["Subject"] = subject
        message.attach(MIMEText(html_body, "html"))

        try:
            await aiosmtplib.send(
                message,
                hostname=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_user or None,
                password=settings.smtp_pass or None,
                start_tls=not settings.smtp_secure,
                use_tls=settings.smtp_secure,
            )
            logger.info("Email sent to %s: %s", to, subject)
            return True
        except Exception as exc:
            logger.error("Failed to send email to %s: %s", to, exc)
            return False

    async def send_verification_email(self, to: str, username: str, token: str) -> bool:
        """Send an email verification link.

        Args:
            to: Recipient email address.
            username: The user's display name.
            token: The verification token.

        Returns:
            True on success, False on failure.
        """
        verify_url = f"{settings.frontend_url}/auth/verify?token={token}"
        if not settings.smtp_host:
            logger.info(
                "Verification link (SMTP not configured): %s",
                verify_url,
            )
        subject = "Verify your CodeBud account"
        html_body = f"""
        <div style="font-family: sans-serif; max-width: 600px; margin: 0 auto;">
            <h2>Welcome to CodeBud, {username}!</h2>
            <p>Thanks for creating your account. Please verify your email address
            by clicking the button below:</p>
            <p style="text-align: center; margin: 30px 0;">
                <a href="{verify_url}"
                   style="background-color: #4f46e5; color: white; padding: 12px 24px;
                          text-decoration: none; border-radius: 6px; font-weight: bold;">
                    Verify Email Address
                </a>
            </p>
            <p>Or copy and paste this link into your browser:</p>
            <p style="word-break: break-all; color: #6b7280;">{verify_url}</p>
            <hr style="margin-top: 30px; border: none; border-top: 1px solid #e5e7eb;">
            <p style="color: #9ca3af; font-size: 12px;">
                If you did not create this account, you can safely ignore this email.
            </p>
        </div>
        """
        return await self.send_email(to, subject, html_body)

    async def send_welcome_email(self, to: str, username: str) -> bool:
        """Send a welcome email after successful verification.

        Args:
            to: Recipient email address.
            username: The user's display name.

        Returns:
            True on success, False on failure.
        """
        dashboard_url = f"{settings.frontend_url}/dashboard"
        subject = "Welcome to CodeBud!"
        html_body = f"""
        <div style="font-family: sans-serif; max-width: 600px; margin: 0 auto;">
            <h2>You're all set, {username}!</h2>
            <p>Your email has been verified and your CodeBud account is now active.</p>
            <p>Next steps:</p>
            <ol>
                <li>Connect your VCS providers (Gitea, GitHub)</li>
                <li>Sync your repositories</li>
                <li>Start getting AI-powered code reviews</li>
            </ol>
            <p style="text-align: center; margin: 30px 0;">
                <a href="{dashboard_url}"
                   style="background-color: #4f46e5; color: white; padding: 12px 24px;
                          text-decoration: none; border-radius: 6px; font-weight: bold;">
                    Go to Dashboard
                </a>
            </p>
        </div>
        """
        return await self.send_email(to, subject, html_body)


email_service = EmailService()
