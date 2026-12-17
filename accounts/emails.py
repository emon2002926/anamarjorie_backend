from django.conf import settings
from django.core.mail import send_mail


def send_reset_code(email, code):
    send_mail(
        subject='Your Diario de Mama verification code',
        message=(
            f'Your verification code is {code}.\n\n'
            f'It expires in {settings.RESET_CODE_TTL_MINUTES} minutes. '
            'If you did not ask to reset your password, you can ignore this email.'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False,
    )


def send_signup_code(email, code):
    send_mail(
        subject='Verify your email for Diario de Mama',
        message=(
            f'Your verification code is {code}.\n\n'
            f'It expires in {settings.RESET_CODE_TTL_MINUTES} minutes. '
            'If you did not try to create an account, you can ignore this email.'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False,
    )
