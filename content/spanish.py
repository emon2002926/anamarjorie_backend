"""Spanish for the starter content. Used once by migration 0006 and by seed_content;
after that it is edited in Django admin (fields "… (Spanish)")."""

REGIONS_ES = {
    'Europe': 'Europa',
    'Asia': 'Asia',
    'Africa': 'África',
    'America': 'América',
    'Serenity': 'Serenidad',
}

# English question -> (question, answer) in Spanish
FAQS_ES = {
    "What is Mom's Diary?": (
        '¿Qué es Diario de Mamá?',
        'Diario de Mamá es un espacio privado para guardar tu camino en la maternidad. Escribe una nota cada día y añade fotos, videos y grabaciones de voz, todo en una hermosa página de diario.'),
    'How do I write a memory?': (
        '¿Cómo escribo un recuerdo?',
        'En Inicio, toca a tu hijo o hija para abrir sus recuerdos. Toca Añadir recuerdo para abrir la página de hoy, o toca el mes para abrir cualquier otro día en el calendario. Escribe tu nota y añade fotos, videos o audio con los botones de la parte inferior de la página. Todo se guarda solo.'),
    'Can I add more than one child?': (
        '¿Puedo añadir más de un hijo o hija?',
        'Sí. Ve a Perfil → Hijos para añadirlo. Cuántos hijos puedes tener depende de tu plan, que encuentras en Perfil → Suscripción. Cada hijo tiene sus propios recuerdos.'),
    'Can I add photos, videos, and audio to a memory?': (
        '¿Puedo añadir fotos, videos y audio a un recuerdo?',
        'Sí. Cada plan tiene un límite diario de fotos, videos y grabaciones de voz. Los botones de la parte inferior de la página de un recuerdo muestran cuántos has usado. Ve a Perfil → Suscripción para ver qué incluye cada plan.'),
    'How do I record a voice memory?': (
        '¿Cómo grabo una nota de voz?',
        'En la página de un recuerdo, toca AUDIO, permite el acceso al micrófono y toca el botón del micrófono para empezar y el de detener para terminar. Puedes escucharla, repetirla o añadirla a tu recuerdo. La duración máxima depende de tu plan: la ves antes de empezar.'),
    'How do I remove a photo, video, or recording?': (
        '¿Cómo elimino una foto, un video o una grabación?',
        'Mantén presionado el elemento en la página del recuerdo y confirma que quieres quitarlo.'),
    'What are the daily backgrounds and the daily inspiration?': (
        '¿Qué son los fondos diarios y la inspiración del día?',
        'Cada día del mes muestra un fondo de diario diferente y un mensaje inspirador. Los fondos dependen de la región que elijas, y la misma imagen vuelve el mismo día de cada mes.'),
    'Can I change my region?': (
        '¿Puedo cambiar mi región?',
        'Sí. Ve a Perfil → Región y elige una nueva. Todos tus días, incluidos los recuerdos anteriores, mostrarán los fondos de la nueva región.'),
    'Can I use my own photos as diary backgrounds?': (
        '¿Puedo usar mis propias fotos como fondos del diario?',
        'Sí, con los planes de pago. Tus fotos reemplazan entonces los fondos de la región.'),
    'Where do I find my favorite days?': (
        '¿Dónde encuentro mis días favoritos?',
        'Los días que guardas como favoritos aparecen en la pestaña Favoritos, donde también puedes quitarlos.'),
    'How can I upgrade my subscription?': (
        '¿Cómo puedo mejorar mi suscripción?',
        'Ve a Perfil → Suscripción, compara los planes y elige el que más te convenga.'),
    'How do I cancel my subscription?': (
        '¿Cómo cancelo mi suscripción?',
        'Las suscripciones se gestionan en la tienda de aplicaciones o con el proveedor de pago que usaste para suscribirte. Cancela allí y tu plan seguirá activo hasta el final del periodo que ya pagaste. Tus recuerdos seguirán a salvo en tu diario.'),
    'I forgot my password. What should I do?': (
        'Olvidé mi contraseña. ¿Qué hago?',
        'En la pantalla de inicio de sesión, toca ¿Olvidaste tu contraseña?, escribe tu correo y te enviaremos un código de verificación. Ingresa el código y elige una contraseña nueva. También puedes cambiar tu contraseña en cualquier momento en Perfil → Cambiar contraseña.'),
    'Is my diary private?': (
        '¿Mi diario es privado?',
        'Sí. Solo tú puedes ver tus recuerdos cuando inicias sesión. No vendemos tu información ni usamos tus recuerdos para publicidad. Puedes leer más en la Política de privacidad.'),
    'How do I delete my account?': (
        '¿Cómo elimino mi cuenta?',
        'Ve a Perfil → Eliminar cuenta. Esto elimina de forma permanente tu perfil y todos tus recuerdos, fotos, videos y grabaciones, y no se puede deshacer.'),
}
