"""Spanish for everything the mobile API says to a person.

The app sends its language in Accept-Language. AppLanguageMiddleware makes it the
active language of the request, so Django's and DRF's own messages come translated,
and tr() translates ours. English is the key: a text missing here stays in English.
"""

from django.utils import translation

SPANISH = {
    # Sign-up, sign-in and password
    'Enter a valid email address.': 'Escribe un correo electrónico válido.',
    'An account with this email already exists.': 'Ya existe una cuenta con este correo.',
    'A 5-digit verification code has been sent to your email.':
        'Enviamos un código de verificación de 5 dígitos a tu correo.',
    'A 5-digit code has been sent to your email.': 'Enviamos un código de 5 dígitos a tu correo.',
    'Please enter the 5-digit verification code.': 'Escribe el código de verificación de 5 dígitos.',
    'Invalid or expired verification code.': 'El código no es correcto o ya venció.',
    'Account created.': 'Cuenta creada.',
    'Email and password are required.': 'Escribe tu correo y tu contraseña.',
    'Invalid email or password.': 'El correo o la contraseña no son correctos.',
    'This account is inactive. Please contact support.':
        'Esta cuenta está inactiva. Ponte en contacto con soporte.',
    'Signed in.': 'Sesión iniciada.',
    'Session expired. Please sign in again.': 'Tu sesión venció. Inicia sesión de nuevo.',
    'Email address is required.': 'Escribe tu correo electrónico.',
    'User does not exist.': 'No existe ninguna cuenta con este correo.',
    'Code verified.': 'Código verificado.',
    'Reset session expired. Please request a new code.':
        'El tiempo para cambiar la contraseña terminó. Pide un código nuevo.',
    'Password updated. You can now sign in.': 'Contraseña actualizada. Ya puedes iniciar sesión.',
    'Password changed successfully.': 'Contraseña cambiada correctamente.',
    'Your current password is incorrect.': 'Tu contraseña actual no es correcta.',
    'Incorrect password.': 'La contraseña no es correcta.',
    'Your account has been deleted.': 'Tu cuenta ha sido eliminada.',
    "We couldn't send the verification email right now. Please try again in a few minutes.":
        'No pudimos enviar el correo de verificación. Inténtalo de nuevo en unos minutos.',
    'Too many wrong passwords. Please wait a minute and try again.':
        'Demasiadas contraseñas incorrectas. Espera un minuto e inténtalo de nuevo.',
    'Too many wrong passwords. Please wait {minutes} minutes and try again.':
        'Demasiadas contraseñas incorrectas. Espera {minutes} minutos e inténtalo de nuevo.',
    'Too many wrong codes. Please ask for a new code.':
        'Demasiados códigos incorrectos. Pide un código nuevo.',
    'You asked for too many codes. Please try again later.':
        'Pediste demasiados códigos. Inténtalo de nuevo más tarde.',
    # Profile
    'Profile updated successfully.': 'Perfil actualizado correctamente.',
    'Profile photo updated.': 'Foto de perfil actualizada.',
    'Please choose an image.': 'Elige una imagen.',
    'Send a list of names.': 'Envía una lista de nombres.',
    'Children saved.': 'Hijos guardados.',
    'Child added.': 'Hijo añadido.',
    'Child saved.': 'Datos guardados.',
    'Child removed.': 'Hijo eliminado.',
    'This child has memories. Update the app to remove them together.':
        'Este hijo tiene recuerdos. Actualiza la aplicación para eliminarlos juntos.',
    'Child not found.': 'No encontramos a este hijo.',
    'The birthday cannot be in the future.': 'La fecha de nacimiento no puede ser futura.',
    'Photo updated.': 'Foto actualizada.',
    'The {plan} plan includes {limit} {noun}. With a bigger plan you can add more.':
        'El plan {plan} incluye {limit} {noun}. Con un plan más grande puedes añadir más.',
    # Days, memories and files
    'Use a date like 2026-12-07.': 'Usa una fecha como 2026-12-07.',
    'Use a month like 2026-12.': 'Usa un mes como 2026-12.',
    'You can only write about today or earlier days.': 'Solo puedes escribir sobre hoy o días anteriores.',
    'Note must be text.': 'La nota debe ser texto.',
    'Memory saved.': 'Recuerdo guardado.',
    'No memory saved for this day yet.': 'Aún no hay ningún recuerdo guardado este día.',
    'Files must be smaller than {mb} MB.': 'Los archivos deben pesar menos de {mb} MB.',
    "This photo can't be used. Please choose another one.": 'No se puede usar esta foto. Elige otra.',
    'This file is not a supported photo.': 'Este archivo no es una foto compatible.',
    'This file is not a supported video.': 'Este archivo no es un video compatible.',
    'This file is not a supported audio.': 'Este archivo no es un audio compatible.',
    'Kind must be photo, video or audio.': 'El tipo debe ser foto, video o audio.',
    'Please choose a file.': 'Elige un archivo.',
    '{kind} memories are not included in the {plan} plan.':
        'Los recuerdos en {kind} no están incluidos en el plan {plan}.',
    'The {plan} plan allows {limit} {noun} per day.': 'El plan {plan} permite {limit} {noun} por día.',
    'The {plan} plan allows {noun} of up to {minutes} min.':
        'El plan {plan} permite {noun} de hasta {minutes} min.',
    'Not enough storage left. The {plan} plan includes {gb} GB.':
        'No queda suficiente espacio. El plan {plan} incluye {gb} GB.',
    'Added to your memory.': 'Añadido a tu recuerdo.',
    'Media not found.': 'No encontramos ese archivo.',
    'Removed.': 'Eliminado.',
    'Added to favorites.': 'Añadido a favoritos.',
    'Removed from favorites.': 'Eliminado de favoritos.',
    # Own backgrounds
    'Using your own photos as backgrounds is part of the paid plans.':
        'Usar tus propias fotos como fondo es parte de los planes de pago.',
    'Position must be a day between 1 and 31.': 'La posición debe ser un día entre 1 y 31.',
    'Background saved.': 'Fondo guardado.',
    'Background not found.': 'No encontramos ese fondo.',
    'Background removed.': 'Fondo eliminado.',
    # Subscriptions
    'Purchases on this platform are not supported yet.': 'Las compras en esta plataforma aún no están disponibles.',
    'Unknown subscription product.': 'No reconocemos esta suscripción.',
    'This purchase is not a subscription.': 'Esta compra no es una suscripción.',
    'This subscription is already linked to another account.': 'Esta suscripción ya está vinculada a otra cuenta.',
    'Subscription updated.': 'Suscripción actualizada.',
    'Plans cannot be changed yet. You have not been charged.':
        'Aún no se puede cambiar de plan. No se te ha cobrado nada.',
    'Unknown plan.': 'No reconocemos este plan.',
    'Plan changed.': 'Plan cambiado.',
    'Subscriptions are not configured on the server yet.':
        'Las suscripciones aún no están configuradas en el servidor.',
    'Missing transaction id.': 'Falta el identificador de la compra.',
    'The App Store could not be reached. Please try again.':
        'No pudimos conectar con la App Store. Inténtalo de nuevo.',
    'This purchase was not found in the App Store.': 'No encontramos esta compra en la App Store.',
    'This purchase belongs to a different app.': 'Esta compra pertenece a otra aplicación.',
    # Other
    'Page not found.': 'No encontramos esa página.',
    'Request failed.': 'La solicitud falló.',
    # Emails
    'Your Diario de Mama verification code': 'Tu código de verificación de Diario de Mamá',
    'Verify your email for Diario de Mama': 'Verifica tu correo para Diario de Mamá',
    (
        'Your verification code is {code}.\n\n'
        'It expires in {minutes} minutes. '
        'If you did not ask to reset your password, you can ignore this email.'
    ): (
        'Tu código de verificación es {code}.\n\n'
        'Vence en {minutes} minutos. '
        'Si no pediste cambiar tu contraseña, puedes ignorar este correo.'
    ),
    (
        'Your verification code is {code}.\n\n'
        'It expires in {minutes} minutes. '
        'If you did not try to create an account, you can ignore this email.'
    ): (
        'Tu código de verificación es {code}.\n\n'
        'Vence en {minutes} minutos. '
        'Si no intentaste crear una cuenta, puedes ignorar este correo.'
    ),
    # Words used inside the texts above
    'Photo': 'foto', 'Video': 'video', 'Audio': 'audio',
    'photo': 'foto', 'photos': 'fotos', 'videos': 'videos', 'audios': 'audios',
    'recordings': 'grabaciones', 'child': 'hijo', 'children': 'hijos',
    'Basic': 'Básico', 'Silver': 'Plata', 'Gold': 'Oro',
    # Field names in front of an error ("Email: …")
    'Email': 'Correo electrónico',
    'Password': 'Contraseña',
    'Old password': 'Contraseña actual',
    'New password': 'Contraseña nueva',
    'Full name': 'Nombre completo',
    'Address': 'Dirección',
    'Region': 'Región',
    'Children': 'Hijos',
    'Name': 'Nombre',
    'Birthday': 'Fecha de nacimiento',
    'Code': 'Código',
    'Note': 'Nota',
    'Kind': 'Tipo',
    'Position': 'Posición',
    'Image': 'Imagen',
}


def is_spanish():
    return (translation.get_language() or '').startswith('es')


def tr(text, **params):
    """[text] in the language of the current request, with its {placeholders} filled."""
    if is_spanish():
        text = SPANISH.get(text, text)
        params = {k: SPANISH.get(v, v) if isinstance(v, str) else v for k, v in params.items()}
    return text.format(**params) if params else text


class AppLanguageMiddleware:
    """Runs mobile API requests in the app's language. The admin panel stays in English."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith('/api/v1/'):
            return self.get_response(request)
        from content.language import request_language

        with translation.override(request_language(request)):
            return self.get_response(request)
