"""The FAQ answers that still described the app as it was: "More" is called
Profile now, a memory saves itself, and the plans have changed."""

from django.db import migrations

# (question, English answers so far, new English answer, Spanish answer so far, new Spanish answer)
CHANGED = [
    (
        'How do I write a memory?',
        [
            "Tap the + button on the bottom bar to open today's page, or open any day from the Memories tab. Type your note, add photos, videos, or audio with the buttons at the bottom of the page, then tap Save.",
        ],
        "Tap the + button on the bottom bar to open today's page, or open any day from the Memories tab. Type your note, and add photos, videos, or audio with the buttons at the bottom of the page. Everything is saved by itself.",
        'Toca el botón + de la barra inferior para abrir la página de hoy, o abre cualquier día desde la pestaña Recuerdos. Escribe tu nota, añade fotos, videos o audio con los botones de la parte inferior de la página y toca Guardar.',
        'Toca el botón + de la barra inferior para abrir la página de hoy, o abre cualquier día desde la pestaña Recuerdos. Escribe tu nota y añade fotos, videos o audio con los botones de la parte inferior de la página. Todo se guarda solo.',
    ),
    (
        'Can I add more than one child?',
        [
            'Yes. Go to More → Children and add as many children as you like.',
        ],
        'Yes. Go to Profile → Children and add as many children as you like.',
        'Sí. Ve a Más → Hijos y añade todos los que quieras.',
        'Sí. Ve a Perfil → Hijos y añade todos los que quieras.',
    ),
    (
        'Can I add photos, videos, and audio to a memory?',
        [
            'Yes. Each plan has a daily limit for each type. The Free plan allows 1 photo and 1 voice recording per day. Paid plans allow up to 5 photos, plus a video and a voice recording. You can see the details by tapping your plan badge (for example Free) at the top of the More screen to open Subscription & Pricing.',
        ],
        'Yes. Each plan has a daily limit for photos, videos, and voice recordings. The buttons at the bottom of a memory page show how many you have used. Go to Profile → Subscription to see what each plan includes.',
        'Sí. Cada plan tiene un límite diario para cada tipo. El plan Gratis permite 1 foto y 1 grabación de voz por día. Los planes de pago permiten hasta 5 fotos, además de un video y una grabación de voz. Para ver los detalles, toca tu plan (por ejemplo, Gratis) en la parte superior de la pantalla Más y abre Suscripción y precios.',
        'Sí. Cada plan tiene un límite diario de fotos, videos y grabaciones de voz. Los botones de la parte inferior de la página de un recuerdo muestran cuántos has usado. Ve a Perfil → Suscripción para ver qué incluye cada plan.',
    ),
    (
        'Can I change my region?',
        [
            'Yes. Go to More → Change Region and pick a new region. All your days, including past memories, then show the backgrounds of the new region.',
            'Yes. Go to More → Change Region and pick a new region. Your past memories keep the background they were created with.',
        ],
        'Yes. Go to Profile → Region and pick a new region. All your days, including past memories, then show the backgrounds of the new region.',
        'Sí. Ve a Más → Cambiar región y elige una nueva. Todos tus días, incluidos los recuerdos anteriores, mostrarán los fondos de la nueva región.',
        'Sí. Ve a Perfil → Región y elige una nueva. Todos tus días, incluidos los recuerdos anteriores, mostrarán los fondos de la nueva región.',
    ),
    (
        'How can I upgrade my subscription?',
        [
            'On the More screen, tap your plan badge (for example Free) at the top to open Subscription & Pricing, compare the Free, Monthly, and Yearly plans, and choose the one that suits you.',
        ],
        'Go to Profile → Subscription, compare the plans, and choose the one that suits you.',
        'En la pantalla Más, toca tu plan (por ejemplo, Gratis) en la parte superior para abrir Suscripción y precios, compara los planes Gratis, Mensual y Anual, y elige el que más te convenga.',
        'Ve a Perfil → Suscripción, compara los planes y elige el que más te convenga.',
    ),
    (
        'I forgot my password. What should I do?',
        [
            'On the sign-in screen tap Forgot Password, enter your email, and we will send you a verification code. Enter the code, then choose a new password. You can also change your password any time under More → Account → Change Password.',
        ],
        'On the sign-in screen tap Forgot Password, enter your email, and we will send you a verification code. Enter the code, then choose a new password. You can also change your password any time under Profile → Change password.',
        'En la pantalla de inicio de sesión, toca ¿Olvidaste tu contraseña?, escribe tu correo y te enviaremos un código de verificación. Ingresa el código y elige una contraseña nueva. También puedes cambiar tu contraseña en cualquier momento en Más → Cuenta → Cambiar contraseña.',
        'En la pantalla de inicio de sesión, toca ¿Olvidaste tu contraseña?, escribe tu correo y te enviaremos un código de verificación. Ingresa el código y elige una contraseña nueva. También puedes cambiar tu contraseña en cualquier momento en Perfil → Cambiar contraseña.',
    ),
    (
        'How do I delete my account?',
        [
            'Go to More → Account → Delete Account. This permanently removes your profile and all of your memories, photos, videos, and recordings, and it cannot be undone.',
        ],
        'Go to Profile → Delete account. This permanently removes your profile and all of your memories, photos, videos, and recordings, and it cannot be undone.',
        'Ve a Más → Cuenta → Eliminar cuenta. Esto elimina de forma permanente tu perfil y todos tus recuerdos, fotos, videos y grabaciones, y no se puede deshacer.',
        'Ve a Perfil → Eliminar cuenta. Esto elimina de forma permanente tu perfil y todos tus recuerdos, fotos, videos y grabaciones, y no se puede deshacer.',
    ),
]


def update_answers(apps, schema_editor):
    """An answer somebody changed by hand stays as it is."""
    faqs = apps.get_model('content', 'Faq').objects.using(schema_editor.connection.alias)
    for question, english, new_english, spanish, new_spanish in CHANGED:
        faqs.filter(question=question, answer__in=english).update(answer=new_english)
        faqs.filter(question=question, answer_es=spanish).update(answer_es=new_spanish)


class Migration(migrations.Migration):
    dependencies = [('content', '0007_inspirationphoto')]
    operations = [migrations.RunPython(update_answers, migrations.RunPython.noop)]
