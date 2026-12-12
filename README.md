# Vigilante de entradas – THE GAME en Alicante

Revisa cada 5 minutos https://mutick.com/e/entradas-the-game-alicante y te avisa por **Telegram** y **e-mail**:

- 🎟️ **«¡Parece que ya están a la venta!»** cuando desaparece el aviso «próximamente entradas a la venta», aparecen tipos de entrada con precio o sale la palabra «agotado».
- ℹ️ **«La página ha cambiado»** ante cualquier otro cambio en el texto (por ejemplo, si anuncian la fecha de inicio de la venta).
- ⚠️ Si durante unos 30 minutos no consigue leer la página, para que sepas que en ese momento no está vigilando.

Funciona gratis en GitHub: no hace falta tener el ordenador encendido.

---

## 1. Crea el bot de Telegram (2 minutos)

1. En Telegram, abre **@BotFather**, escribe `/newbot` y elige un nombre. Te dará un **token**, algo así como `123456789:AAH...`. Guárdalo.
2. Abre el chat con tu bot nuevo y mándale cualquier mensaje («hola»).
3. En el navegador, abre esta dirección poniendo tu token:
   `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`
   Busca `"chat":{"id":` y apunta ese número. Ese es tu **chat id**.

## 2. Prepara el e-mail (si usas Gmail)

Gmail no deja usar tu contraseña normal. Necesitas una **contraseña de aplicación**:

1. Ve a https://myaccount.google.com/apppasswords (hay que tener activada la verificación en dos pasos).
2. Crea una con el nombre «vigilante» y copia la contraseña de 16 letras.

Si no quieres e-mail, sáltate este paso. El vigilante funcionará solo con Telegram.

## 3. Sube esto a GitHub

1. Crea una cuenta en https://github.com si no la tienes.
2. Haz clic en **New repository**, ponle de nombre `vigilante-entradas` y márcalo como **Public**. Ser público hace que los minutos de ejecución sean gratis e ilimitados. Tus claves no quedan visibles, porque van en «Secrets».
3. En el repositorio vacío, haz clic en **uploading an existing file** y arrastra **todo el contenido** de la carpeta descomprimida, incluida la carpeta `.github`.
   - Si tu ordenador oculta la carpeta `.github` (en Mac: Cmd+Shift+. para verla), créala a mano: **Add file → Create new file**, escribe como nombre `.github/workflows/vigilar-entradas.yml` y pega dentro el contenido de ese archivo.
4. Haz clic en **Commit changes**.

## 4. Mete tus claves (Secrets)

Ve a **Settings → Secrets and variables → Actions → New repository secret** y crea estos secretos, uno por uno:

| Nombre               | Valor                                           |
|----------------------|-------------------------------------------------|
| `TELEGRAM_TOKEN`     | El token de @BotFather                          |
| `TELEGRAM_CHAT_ID`   | Tu chat id                                      |
| `SMTP_USUARIO`       | Tu Gmail (ej. `nombre@gmail.com`)               |
| `SMTP_CONTRASENA`    | La contraseña de aplicación de 16 letras        |
| `EMAIL_DESTINO`      | Dónde quieres recibir el aviso (puede ser el mismo Gmail) |

Si tu correo no es Gmail, añade también `SMTP_SERVIDOR` (y `SMTP_PUERTO` si no es el 465).

## 5. Pruébalo y actívalo

1. Pestaña **Actions**. Si pregunta, haz clic en **I understand my workflows, go ahead and enable them**.
2. Elige **Vigilar entradas**, haz clic en **Run workflow**, marca **«Enviar solo un mensaje de prueba»** y ejecútalo. Te debería llegar «🧪 Prueba del vigilante de entradas» por Telegram y por e-mail.
3. Vuelve a hacer clic en **Run workflow**, esta vez **sin** marcar la casilla. Te llegará «✅ Vigilante activado» con la situación de partida. A partir de ahí se ejecuta solo cada ~5 minutos.

**Comprobación importante:** si en vez de «✅ Vigilante activado» no llega nada, abre la ejecución en Actions y mira el registro. Si pone «No se pudo revisar la página», significa que la web bloquea a GitHub. En ese caso hay que usar otro método.

## Comandos del bot

Todos los avisos llevan un botón **🎟️ Ir a la web de entradas**. Además, puedes escribirle al bot:

- `/estado`: te dice si ya están a la venta y cuándo revisó la página por última vez.
- `/web`: te manda el botón para abrir la web.
- `/prueba`: envía un mensaje de prueba.

El bot responde en unos minutos, no al instante, porque lee tus mensajes cada vez que revisa la web. Solo responde a tu chat (`TELEGRAM_CHAT_ID`).

## Para apagarlo

**Actions → Vigilar entradas → «···» → Disable workflow**. Hazlo cuando ya tengas tus entradas o después del concierto (27/02/2027).

## Notas

- GitHub a veces retrasa las ejecuciones programadas unos minutos, sobre todo en horas punta. No es instantáneo, pero suele ir con 5–15 minutos de margen.
- Una vez al día el vigilante guarda un pequeño cambio en `estado.json`. Es normal y evita que GitHub desactive la tarea por inactividad.
- Para vigilar otro evento, crea en **Settings → Secrets and variables → Actions → Variables** una variable `URL_EVENTO` con la nueva dirección y borra `estado.json` para empezar de cero.
