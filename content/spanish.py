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
        'Toca el botón + de la barra inferior para abrir la página de hoy, o abre cualquier día desde la pestaña Recuerdos. Escribe tu nota, añade fotos, videos o audio con los botones de la parte inferior de la página y toca Guardar.'),
    'Can I add more than one child?': (
        '¿Puedo añadir más de un hijo o hija?',
        'Sí. Ve a Más → Hijos y añade todos los que quieras.'),
    'Can I add photos, videos, and audio to a memory?': (
        '¿Puedo añadir fotos, videos y audio a un recuerdo?',
        'Sí. Cada plan tiene un límite diario para cada tipo. El plan Gratis permite 1 foto y 1 grabación de voz por día. Los planes de pago permiten hasta 5 fotos, además de un video y una grabación de voz. Para ver los detalles, toca tu plan (por ejemplo, Gratis) en la parte superior de la pantalla Más y abre Suscripción y precios.'),
    'How do I record a voice memory?': (
        '¿Cómo grabo una nota de voz?',
        'En la página de un recuerdo, toca AUDIO, permite el acceso al micrófono y toca el botón del micrófono para empezar y el de detener para terminar. Puedes escucharla, repetirla o añadirla a tu recuerdo. Las grabaciones pueden durar hasta 5 minutos.'),
    'How do I remove a photo, video, or recording?': (
        '¿Cómo elimino una foto, un video o una grabación?',
        'Mantén presionado el elemento en la página del recuerdo y confirma que quieres quitarlo.'),
    'What are the daily backgrounds and the daily inspiration?': (
        '¿Qué son los fondos diarios y la inspiración del día?',
        'Cada día del mes muestra un fondo de diario diferente y un mensaje inspirador. Los fondos dependen de la región que elijas, y la misma imagen vuelve el mismo día de cada mes.'),
    'Can I change my region?': (
        '¿Puedo cambiar mi región?',
        'Sí. Ve a Más → Cambiar región y elige una nueva. Todos tus días, incluidos los recuerdos anteriores, mostrarán los fondos de la nueva región.'),
    'Can I use my own photos as diary backgrounds?': (
        '¿Puedo usar mis propias fotos como fondos del diario?',
        'Sí, con los planes de pago. Tus fotos reemplazan entonces los fondos de la región.'),
    'Where do I find my favorite days?': (
        '¿Dónde encuentro mis días favoritos?',
        'Los días que guardas como favoritos aparecen en la pestaña Favoritos, donde también puedes quitarlos.'),
    'How can I upgrade my subscription?': (
        '¿Cómo puedo mejorar mi suscripción?',
        'En la pantalla Más, toca tu plan (por ejemplo, Gratis) en la parte superior para abrir Suscripción y precios, compara los planes Gratis, Mensual y Anual, y elige el que más te convenga.'),
    'How do I cancel my subscription?': (
        '¿Cómo cancelo mi suscripción?',
        'Las suscripciones se gestionan en la tienda de aplicaciones o con el proveedor de pago que usaste para suscribirte. Cancela allí y tu plan seguirá activo hasta el final del periodo que ya pagaste. Tus recuerdos seguirán a salvo en tu diario.'),
    'I forgot my password. What should I do?': (
        'Olvidé mi contraseña. ¿Qué hago?',
        'En la pantalla de inicio de sesión, toca ¿Olvidaste tu contraseña?, escribe tu correo y te enviaremos un código de verificación. Ingresa el código y elige una contraseña nueva. También puedes cambiar tu contraseña en cualquier momento en Más → Cuenta → Cambiar contraseña.'),
    'Is my diary private?': (
        '¿Mi diario es privado?',
        'Sí. Solo tú puedes ver tus recuerdos cuando inicias sesión. No vendemos tu información ni usamos tus recuerdos para publicidad. Puedes leer más en la Política de privacidad.'),
    'How do I delete my account?': (
        '¿Cómo elimino mi cuenta?',
        'Ve a Más → Cuenta → Eliminar cuenta. Esto elimina de forma permanente tu perfil y todos tus recuerdos, fotos, videos y grabaciones, y no se puede deshacer.'),
}
