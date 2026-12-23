import logging

from django.conf import settings
from django.core.mail import send_mail
from rest_framework import status
from rest_framework.exceptions import APIException

from common.i18n import tr

logger = logging.getLogger(__name__)


class MailDeliveryError(APIException):
    """The mail server refused or could not be reached (bad SMTP login, blocked port…).

    Raised instead of letting Django answer with an empty HTML 500, so the apps get a
    readable message and the real cause is written to the server log.
    """

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "We couldn't send the verification email right now. Please try again in a few minutes."
    default_code = 'mail_unavailable'


def _deliver(email, subject, message):
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
    except Exception:
        logger.exception('Could not send "%s" to %s', subject, email)
        raise MailDeliveryError()


def send_reset_code(email, code):
    _deliver(
        email,
        tr('Your Diario de Mama verification code'),
        tr(
            'Your verification code is {code}.\n\n'
            'It expires in {minutes} minutes. '
            'If you did not ask to reset your password, you can ignore this email.',
            code=code, minutes=settings.RESET_CODE_TTL_MINUTES,
        ),
    )


def send_signup_code(email, code):
    _deliver(
        email,
        tr('Verify your email for Diario de Mama'),
        tr(
            'Your verification code is {code}.\n\n'
            'It expires in {minutes} minutes. '
            'If you did not try to create an account, you can ignore this email.',
            code=code, minutes=settings.RESET_CODE_TTL_MINUTES,
        ),
    )
