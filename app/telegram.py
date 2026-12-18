"""Bot de Telegram de «España en datos».

El bot vive dentro del mismo FastAPI del backend y se sirve por webhook
(POST /telegram/webhook). No usa ninguna librería de Telegram: recibe el
update, reutiliza el pipeline interno de consultas (``execute_query``) y
responde con la API HTTP de Telegram.

Credenciales solo por variables de entorno, nunca en el repo:
- ``TELEGRAM_BOT_TOKEN``: token del bot que entrega BotFather.
- ``TELEGRAM_WEBHOOK_SECRET``: secreto que Telegram envía en el header
  ``X-Telegram-Bot-Api-Secret-Token``; sin él el webhook responde 403.
"""

import logging
import os
import time
from collections import OrderedDict, deque

import httpx

from . import main as main_module
from .main import execute_query, number

LOGGER = logging.getLogger(__name__)
TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096

# Contexto conversacional por chat: solo el último plan válido (o el plan
# pendiente de una pregunta por el ámbito), en memoria, sin disco. Se
# borra con /start; al reiniciar el proceso se pierde, como el resto de
# cachés en memoria. Con tope, como VISITS y CACHE en main.
CONTEXTS = OrderedDict()
MAX_CONTEXTS = 4096

HELP_TEXT = (
    "Hola, soy España en datos. Pregúntame por un dato oficial del INE y te "
    "respondo con la cifra, la fuente y el periodo.\n\n"
    "Estoy en pruebas: a veces puedo fallar o no entender una pregunta. Si te "
    "pasa, repite la pregunta y, si el fallo persiste, escríbeme directamente.\n\n"
    "Ejemplos:\n"
    "• ¿Cuál es la población de España en 2025?\n"
    "• ¿Cuánto subió la cesta de la compra en Madrid en 2024?\n"
    "• Tasa de paro de Andalucía en 2024\n"
    "• ¿Cuántos habitantes tendrá España en 2050 según la proyección del INE?\n\n"
    "Cubro inflación (IPC), paro, población, vivienda, salarios y las "
    "proyecciones oficiales de población y hogares, en España, por comunidad "
    "autónoma, por provincia y por municipio. También respondo rankings de las 17 comunidades, "
    "la variación mensual del IPC, la vivienda de segunda mano y la mediana "
    "salarial. No hago predicciones: las proyecciones son las oficiales del "
    "INE y van siempre etiquetadas como tales. Cuando "
    "la respuesta tiene una serie, te envío también el gráfico y el CSV con "
    "los datos. También puedes verme en la web: "
    "https://espana-en-datos-5q8.pages.dev"
)


def build_csv(result: dict) -> str:
    """Mismo CSV que la web: Territorio;Periodo;Valor;Unidad;Estado.

    Columnas y formato idénticos a la exportación de la web (campos entre
    comillas, CRLF, BOM), para que el archivo se abra igual en Excel.
    """
    rows = [["Territorio", "Periodo", "Valor", "Unidad", "Estado"]]
    for row in result.get("table") or []:
        rows.append([row.get("territory", ""), row.get("period", ""), row.get("value", ""),
                     row.get("unit", ""), row.get("status") or ""])
    lines = []
    for row in rows:
        cells = []
        for field in row:
            value = str(field)
            # La protección anti-fórmulas solo se aplica a los campos de
            # texto, como en la exportación de la web: un valor numérico
            # negativo (-0,5) es un número, no una fórmula, y con el
            # apóstrofo Excel lo trataría como texto.
            if isinstance(field, str) and value[:1] in ("=", "+", "@", "-"):
                value = "'" + value
            cells.append('"' + value.replace('"', '""') + '"')
        lines.append(",".join(cells))
    return "\ufeff" + "\r\n".join(lines) + "\r\n"


def format_result(result: dict) -> str:
    """Resultado de la API web en texto plano para Telegram.

    Sin Markdown: las cifras usan comas y guiones que habría que escapar,
    y un formato roto dejaría el mensaje sin enviar.
    """
    if result.get("status") != "ok":
        text = result.get("answer") or "No he podido responder a esa pregunta."
        warnings = result.get("warnings") or []
        if warnings:
            text += "\n\n" + "\n".join(warnings)
        return text
    parts = [result["answer"]]
    if result.get("interpretation"):
        parts.append(result["interpretation"])
    source = result.get("source") or {}
    if source.get("status"):
        parts.append(f'Estado de los datos: {source["status"]}')
    if source.get("table_updated"):
        parts.append(f'Tabla actualizada por el INE: {source["table_updated"]}')
    for series in result.get("series") or []:
        points = series.get("points") or []
        if len(points) > 1:
            first, last = points[0], points[-1]
            parts.append(
                f'{series["name"]}: {number(first["value"])} {first["unit"]} '
                f'({first["period"]}) → {number(last["value"])} {last["unit"]} ({last["period"]})'
            )
    for warning in result.get("warnings") or []:
        parts.append(warning)
    if source.get("url"):
        parts.append(f'Fuente oficial: {source["url"]}')
    return "\n\n".join(parts)


def split_message(text: str) -> list[str]:
    """Telegram admite como máximo 4096 caracteres por mensaje."""
    if len(text) <= MAX_MESSAGE_LENGTH:
        return [text]
    chunks, rest = [], text
    while len(rest) > MAX_MESSAGE_LENGTH:
        cut = rest.rfind("\n\n", 0, MAX_MESSAGE_LENGTH)
        cut = cut if cut > 0 else MAX_MESSAGE_LENGTH
        chunks.append(rest[:cut])
        rest = rest[cut:].lstrip("\n")
    if rest:
        chunks.append(rest)
    return chunks


async def send_message(chat_id: int, text: str) -> None:
    """Envía el texto al chat. Si no hay token, registra y no hace nada."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        LOGGER.warning("Telegram sin configurar: falta TELEGRAM_BOT_TOKEN.")
        return
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for chunk in split_message(text):
                response = await client.post(
                    f"{TELEGRAM_API}/bot{token}/sendMessage",
                    json={"chat_id": chat_id, "text": chunk},
                )
                response.raise_for_status()
    except Exception as exc:
        # No se registra el texto del mensaje ni el token.
        LOGGER.warning("No se pudo enviar el mensaje de Telegram: %s", type(exc).__name__)


async def send_photo(chat_id: int, image: bytes, caption: str) -> None:
    """Envía el gráfico como foto. Sin token o sin imagen, no hace nada."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or not image:
        return
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{TELEGRAM_API}/bot{token}/sendPhoto",
                data={"chat_id": str(chat_id), "caption": caption[:1024]},
                files={"photo": ("espana-en-datos.png", image, "image/png")},
            )
            response.raise_for_status()
    except Exception as exc:
        LOGGER.warning("No se pudo enviar el gráfico de Telegram: %s", type(exc).__name__)


async def send_document(chat_id: int, content: str, filename: str) -> None:
    """Envía el CSV con los datos. Sin token, no hace nada."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{TELEGRAM_API}/bot{token}/sendDocument",
                data={"chat_id": str(chat_id)},
                files={"document": (filename, content.encode("utf-8"), "text/csv")},
            )
            response.raise_for_status()
    except Exception as exc:
        LOGGER.warning("No se pudo enviar el CSV de Telegram: %s", type(exc).__name__)


def _rate_limited(chat_id: int) -> bool:
    """Mismo límite que la web (RATE por minuto), por chat en vez de por IP."""
    now = time.monotonic()
    key = f"telegram:{chat_id}"
    visits = main_module.VISITS.setdefault(key, deque())
    main_module.VISITS.move_to_end(key)
    while visits and now - visits[0] >= 60:
        visits.popleft()
    if len(visits) >= main_module.RATE:
        return True
    visits.append(now)
    return False


async def handle_update(update: dict, request) -> None:
    """Procesa un update de Telegram: solo mensajes con texto."""
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = message.get("text")
    if chat_id is None or not isinstance(text, str):
        return
    text = text.strip()
    if not text:
        return
    if _rate_limited(chat_id):
        await send_message(chat_id, "Hay demasiadas consultas. Inténtalo en un minuto.")
        return
    command = text.split()[0]
    if command in ("/start", "/help"):
        if command == "/start":
            CONTEXTS.pop(chat_id, None)
        await send_message(chat_id, HELP_TEXT)
        return
    if len(text) > 400:
        await send_message(chat_id, "La pregunta es demasiado larga. Prueba con una más corta.")
        return
    result = await execute_query(text, request, context=CONTEXTS.get(chat_id))
    if result.get("plan") is not None:
        CONTEXTS[chat_id] = result["plan"]
        CONTEXTS.move_to_end(chat_id)
        if len(CONTEXTS) > MAX_CONTEXTS:
            CONTEXTS.popitem(last=False)
    await send_message(chat_id, format_result(result))
    if result.get("status") == "ok" and result.get("table"):
        from .chart import render_chart

        image = render_chart(result)
        if image:
            await send_photo(chat_id, image, result.get("answer", "")[:1024])
        await send_document(chat_id, build_csv(result), "espana-en-datos.csv")
