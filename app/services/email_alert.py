from flask import current_app
from flask_mail import Message
from ..extensions import mail
from ..models import User, WeatherAlert


def send_weather_alerts_to_users(new_alerts):
    """
    Send an email to every verified farmer with an email address
    whenever a new dangerous weather alert is detected.
    """
    if not new_alerts:
        return 0

    if not current_app.config.get("MAIL_USERNAME"):
        current_app.logger.info("Mail not configured — skipping email alerts.")
        return 0

    users = User.query.filter(
        User.email.isnot(None),
        User.role == "farmer",
    ).all()

    sent = 0
    for user in users:
        try:
            _send_alert_email(user, new_alerts)
            sent += 1
        except Exception as e:
            current_app.logger.warning(
                "Email to %s failed: %s", user.email, e
            )
    current_app.logger.info("Weather alert emails sent: %s", sent)
    return sent


def _send_alert_email(user, alerts):
    subject = f"⚠️ MAIMS Weather Alert — {len(alerts)} warning(s)"

    lines = [f"Hello {user.full_name},\n"]
    lines.append(
        "The MAIMS system has detected dangerous weather "
        "in the next 48 hours for your area:\n"
    )

    for a in alerts:
        lines.append(f"• {a.alert_type.replace('_', ' ').title()} "
                     f"({a.severity.upper()})")
        lines.append(f"  {a.description}")
        lines.append(f"  What to do: {a.advice}")
        lines.append(f"  Source: {a.source}\n")

    lines.append(
        "\nLog in to MAIMS to see the full forecast: "
        "http://127.0.0.1:5000/weather/\n"
    )
    lines.append(
        "\n— MAIMS, Mobile Agricultural Information & "
        "Management System for Lesotho"
    )

    msg = Message(
        subject=subject,
        recipients=[user.email],
        body="\n".join(lines),
    )
    mail.send(msg)