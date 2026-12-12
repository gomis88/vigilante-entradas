#!/usr/bin/env python3
"""
Vigilante de entradas: revisa una página de venta y avisa por Telegram y/o e-mail
cuando parece que las entradas salen a la venta (o cuando la página cambia).

Solo usa la biblioteca estándar de Python: no hace falta instalar nada.

Configuración (variables de entorno / Secrets de GitHub):
  URL_EVENTO          Página a vigilar (por defecto, la de THE GAME en Alicante)
  TELEGRAM_TOKEN      Token del bot de Telegram (de @BotFather)
  TELEGRAM_CHAT_ID    Tu chat id de Telegram
  SMTP_USUARIO        Tu cuenta de correo que envía (p. ej. tu Gmail)
  SMTP_CONTRASENA     Contraseña de aplicación de esa cuenta
  EMAIL_DESTINO       Dónde quieres recibir el aviso (puede ser el mismo Gmail)
  SMTP_SERVIDOR       Opcional, por defecto smtp.gmail.com
  SMTP_PUERTO         Opcional, por defecto 465 (SSL)
  MODO_PRUEBA         Si vale "true", solo envía un mensaje de prueba y termina.
"""

import difflib
import json
import os
import re
import smtplib
import ssl
import sys
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from email.message import EmailMessage
from html.parser import HTMLParser
from pathlib import Path

URL_EVENTO = os.environ.get("URL_EVENTO") or "https://mutick.com/e/entradas-the-game-alicante"
FICHERO_ESTADO = Path(os.environ.get("FICHERO_ESTADO", "estado.json"))

# Texto que hoy indica que aún NO están a la venta (se compara sin tildes ni mayúsculas).
MARCADOR_NO_VENTA = "proximamente"
# Texto que confirma que hemos leído la página correcta (si falta, algo va mal: bloqueo, error...).
MARCADOR_PAGINA_OK = "the game"
# Avisar de que el vigilante está "ciego" tras este número de fallos seguidos (~ cada 5 min).
FALLOS_ANTES_DE_AVISAR = 6

ZONA = ZoneInfo("Europe/Madrid")
PRECIO_RE = re.compile(r"\d+[.,]\d{2}\s*€")


# ---------------------------------------------------------------- lectura de la página

class _ExtractorTexto(HTMLParser):
    IGNORAR = {"script", "style", "noscript", "svg", "template", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lineas = []
        self._ignorando = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORAR:
            self._ignorando += 1

    def handle_endtag(self, tag):
        if tag in self.IGNORAR and self._ignorando:
            self._ignorando -= 1

    def handle_data(self, data):
        if self._ignorando:
            return
        texto = " ".join(data.split())
        if texto:
            self.lineas.append(texto)


def descargar(url):
    peticion = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "es-ES,es;q=0.9",
        "Cache-Control": "no-cache",
    })
    with urllib.request.urlopen(peticion, timeout=30) as r:
        juego = r.headers.get_content_charset() or "utf-8"
        return r.read().decode(juego, errors="replace")


def texto_visible(html):
    p = _ExtractorTexto()
    p.feed(html)
    return p.lineas


def normalizar(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def analizar(lineas):
    plano = normalizar("\n".join(lineas))
    return {
        "pagina_ok": MARCADOR_PAGINA_OK in plano,
        "menciones_proximamente": plano.count(MARCADOR_NO_VENTA),
        "precios": len(PRECIO_RE.findall("\n".join(lineas))),
        "agotado": ("agotad" in plano) or ("sold out" in plano),
    }


# ---------------------------------------------------------------- avisos

def _telegram(metodo, **parametros):
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    datos = urllib.parse.urlencode(parametros).encode()
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    with urllib.request.urlopen(url, data=datos, timeout=30) as r:
        return json.loads(r.read().decode())


def telegram_configurado():
    return bool(os.environ.get("TELEGRAM_TOKEN", "").strip()
                and os.environ.get("TELEGRAM_CHAT_ID", "").strip())


def enviar_telegram(texto):
    if not telegram_configurado():
        return "Telegram no configurado"
    boton = {"inline_keyboard": [[{"text": "🎟️ Ir a la web de entradas", "url": URL_EVENTO}]]}
    _telegram("sendMessage",
              chat_id=os.environ["TELEGRAM_CHAT_ID"].strip(),
              text=texto,
              disable_web_page_preview="true",
              reply_markup=json.dumps(boton))
    return "Telegram enviado"


def enviar_email(asunto, texto):
    usuario = os.environ.get("SMTP_USUARIO", "").strip()
    clave = os.environ.get("SMTP_CONTRASENA", "").strip()
    destino = os.environ.get("EMAIL_DESTINO", "").strip() or usuario
    if not (usuario and clave and destino):
        return "E-mail no configurado"
    servidor = os.environ.get("SMTP_SERVIDOR", "").strip() or "smtp.gmail.com"
    puerto = int(os.environ.get("SMTP_PUERTO", "").strip() or 465)
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = usuario
    msg["To"] = destino
    msg.set_content(texto)
    if puerto == 465:
        with smtplib.SMTP_SSL(servidor, puerto, context=ssl.create_default_context(), timeout=30) as s:
            s.login(usuario, clave)
            s.send_message(msg)
    else:
        with smtplib.SMTP(servidor, puerto, timeout=30) as s:
            s.starttls(context=ssl.create_default_context())
            s.login(usuario, clave)
            s.send_message(msg)
    return "E-mail enviado"


def avisar(asunto, cuerpo):
    texto = f"{asunto}\n\n{cuerpo}\n\n{URL_EVENTO}"
    print(f"AVISO: {asunto}")
    for canal, funcion in (("Telegram", lambda: enviar_telegram(texto)),
                           ("E-mail", lambda: enviar_email(asunto, texto))):
        try:
            print(f"  {funcion()}")
        except Exception as e:  # un canal caído no debe impedir el otro
            print(f"  ERROR enviando por {canal}: {e}", file=sys.stderr)


# ---------------------------------------------------------------- estado

def cargar_estado():
    if FICHERO_ESTADO.exists():
        try:
            return json.loads(FICHERO_ESTADO.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def guardar_estado(estado):
    FICHERO_ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resumen(a):
    return (f"menciones de «próximamente»: {a['menciones_proximamente']} · "
            f"precios en la página: {a['precios']}"
            + (" · aparece «agotado»" if a["agotado"] else ""))


# ---------------------------------------------------------------- comandos del bot

COMANDOS = [
    {"command": "estado", "description": "Cómo está la página de entradas"},
    {"command": "web", "description": "Enlace a la web de entradas"},
    {"command": "prueba", "description": "Enviar un mensaje de prueba"},
]


def atender_comandos(estado, analisis, error):
    """Lee los mensajes que le has escrito al bot desde la última ejecución y los responde."""
    if not telegram_configurado():
        return
    mi_chat = os.environ["TELEGRAM_CHAT_ID"].strip()
    try:
        if not estado.get("comandos_registrados"):
            _telegram("setMyCommands", commands=json.dumps(COMANDOS))
            estado["comandos_registrados"] = True

        respuesta = _telegram("getUpdates", offset=estado.get("telegram_offset", 0), timeout=0,
                              allowed_updates=json.dumps(["message"]))
        for upd in respuesta.get("result", []):
            estado["telegram_offset"] = upd["update_id"] + 1
            msg = upd.get("message") or {}
            if str(msg.get("chat", {}).get("id")) != mi_chat:
                continue  # solo te responde a ti
            orden = (msg.get("text") or "").strip().split("@")[0].split(" ")[0].lower()
            if orden == "/web":
                enviar_telegram("Aquí tienes la web de las entradas 👇")
            elif orden == "/prueba":
                enviar_telegram("🧪 Prueba del vigilante de entradas\n\nLos avisos funcionan correctamente.")
            elif orden == "/estado":
                hora = datetime.now(ZONA).strftime("%d/%m %H:%M")
                if error:
                    texto = f"⚠️ Ahora mismo no puedo leer la página ({hora}).\nError: {error}"
                else:
                    venta = ("🎟️ Parece que YA están a la venta." if estado.get("avisado_venta")
                             else "⏳ Todavía no están a la venta.")
                    texto = f"{venta}\nÚltima revisión: {hora}\n{resumen(analisis)}"
                enviar_telegram(texto)
            elif orden in ("/start", "/ayuda", "/help"):
                enviar_telegram("Hola 👋 Vigilo la página de las entradas y te aviso cuando cambie.\n\n"
                                "/estado – cómo está la página\n/web – enlace a la web\n/prueba – mensaje de prueba\n\n"
                                "Respondo en unos minutos: reviso los mensajes cada vez que reviso la web.")
    except Exception as e:
        print(f"  ERROR atendiendo comandos de Telegram: {e}", file=sys.stderr)


# ---------------------------------------------------------------- principal

def revisar_pagina(estado):
    """Revisa la web, envía los avisos que toquen y devuelve (analisis, error)."""
    try:
        lineas = texto_visible(descargar(URL_EVENTO))
        analisis = analizar(lineas)
        if not analisis["pagina_ok"]:
            raise RuntimeError("la página no contiene el texto esperado (¿bloqueo, error o página cambiada de dirección?)")
    except Exception as e:
        fallos = estado.get("fallos_seguidos", 0) + 1
        estado["fallos_seguidos"] = fallos
        print(f"No se pudo revisar la página ({fallos} fallos seguidos): {e}")
        if fallos == FALLOS_ANTES_DE_AVISAR:
            avisar("⚠️ El vigilante de entradas no puede leer la página",
                   f"Lleva {fallos} intentos seguidos fallando. Último error: {e}\n"
                   "Mientras tanto, revísala tú de vez en cuando. Te aviso cuando vuelva a funcionar.")
        return None, e

    if estado.get("fallos_seguidos", 0) >= FALLOS_ANTES_DE_AVISAR:
        avisar("✅ El vigilante de entradas vuelve a funcionar",
               f"Puedo leer la página de nuevo. Estado actual: {resumen(analisis)}")
    estado["fallos_seguidos"] = 0

    # Primera ejecución: guardar la situación de partida y confirmar que todo funciona
    if "base" not in estado:
        estado["base"] = analisis
        estado["lineas"] = lineas
        estado["avisado_venta"] = False
        print("Primera revisión, situación de partida:", resumen(analisis))
        avisar("✅ Vigilante de entradas activado",
               f"Revisaré la página cada pocos minutos.\nSituación de partida: {resumen(analisis)}\n\n"
               "Puedes escribirme /estado, /web o /prueba (respondo en unos minutos).")
        return analisis, None

    base = estado["base"]
    print("Revisión:", resumen(analisis))

    # ¿Parece que ya se venden?
    motivos = []
    if analisis["menciones_proximamente"] < base["menciones_proximamente"]:
        motivos.append("ha desaparecido el aviso «próximamente entradas a la venta»")
    if analisis["precios"] > base["precios"]:
        motivos.append("han aparecido nuevos precios (probablemente los tipos de entrada)")
    if analisis["agotado"] and not base.get("agotado"):
        motivos.append("aparece la palabra «agotado» (puede que algún tipo de entrada ya se haya vendido)")

    cambios = [l for l in difflib.unified_diff(estado.get("lineas", []), lineas, lineterm="", n=0)
               if l.startswith("+") and not l.startswith("+++") and "copyright" not in l.lower()]

    if motivos and not estado.get("avisado_venta"):
        avisar("🎟️ ¡Parece que ya están a la venta las entradas!",
               "Motivos: " + "; ".join(motivos) + ".\n\n"
               + ("Texto nuevo en la página:\n" + "\n".join(cambios[:15]) if cambios else ""))
        estado["avisado_venta"] = True
    elif cambios:
        # Cualquier otro cambio en el texto (p. ej. anuncian la fecha de venta)
        avisar("ℹ️ La página de las entradas ha cambiado",
               "Texto nuevo:\n" + "\n".join(cambios[:15])
               + ("\n…" if len(cambios) > 15 else "")
               + f"\n\nEstado: {resumen(analisis)}")

    estado["lineas"] = lineas
    return analisis, None


def main():
    if os.environ.get("MODO_PRUEBA", "").lower() == "true":
        avisar("🧪 Prueba del vigilante de entradas",
               "Si te llega este mensaje, los avisos funcionan correctamente.")
        return

    estado = cargar_estado()
    estado["ultima_revision"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")  # un commit al día mantiene vivo el repo
    analisis, error = revisar_pagina(estado)
    atender_comandos(estado, analisis, error)
    guardar_estado(estado)


if __name__ == "__main__":
    main()
