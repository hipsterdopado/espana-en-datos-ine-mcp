"""Bot de WhatsApp de «España en datos».

Sigue el mismo pipeline que el bot de Telegram (``app/telegram.py``):
el webhook recibe el mensaje, reutiliza ``execute_query`` y responde con
el mismo formato de texto plano. Solo cambia el transporte: la API de
WhatsApp Business (Meta Graph API).

Credenciales solo por variables de entorno, nunca en el repo:
- ``WHATSAPP_APP_SECRET``: secreto de la app de Meta; verifica la firma
  ``X-Hub-Signature-256`` de cada llamada. Sin él el webhook responde 403.
- ``WHATSAPP_VERIFY_TOKEN``: token que Meta envía al verificar el webhook.
- ``WHATSAPP_TOKEN``: token de acceso de la app para enviar mensajes.
- ``WHATSAPP_PHONE_NUMBER_ID``: identificador del número de WhatsApp Business.

El contrato con la Graph API está implementado según la documentación
pública de Meta, pero **no verificado en vivo en esta fase**: no hay app
de Meta ni número de WhatsApp Business en este entorno. Ver
``docs/whatsapp.md``.
"""

import hashlib
import hmac
import logging
import os
import time
from collections import deque

import httpx

from . import main as main_module
from .main import execute_query
from .telegram import HELP_TEXT, format_result, split_message

LOGGER = logging.getLogger(__name__)
GRAPH_API = "https://graph.facebook.com/v21.0"


def verify_signature(secret: str, body: bytes, header: str) -> bool:
    """Comprueba la firma HMAC-SHA256 de Meta sobre el cuerpo crudo."""
    if not secret or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header[7:], expected)


async def send_message(to: str, text: str) -> None:
    """Envía el texto al chat. Si no hay credenciales, registra y no hace nada."""
    token = os.getenv("WHATSAPP_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    if not token or not phone_number_id:
        LOGGER.warning("WhatsApp sin configurar: faltan WHATSAPP_TOKEN o WHATSAPP_PHONE_NUMBER_ID.")
        return
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for chunk in split_message(text):
                response = await client.post(
                    f"{GRAPH_API}/{phone_number_id}/messages",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"messaging_product": "whatsapp", "to": to,
                          "type": "text", "text": {"body": chunk, "preview_url": False}},
                )
                response.raise_for_status()
    except Exception as exc:
        LOGGER.warning("No se pudo enviar el mensaje de WhatsApp: %s", type(exc).__name__)


def _rate_limited(sender: str) -> bool:
    """Mismo límite que la web (RATE por minuto), por remitente."""
    now = time.monotonic()
    key = f"whatsapp:{sender}"
    visits = main_module.VISITS.setdefault(key, deque())
    main_module.VISITS.move_to_end(key)
    while visits and now - visits[0] >= 60:
        visits.popleft()
    if len(visits) >= main_module.RATE:
        return True
    visits.append(now)
    return False


async def handle_update(payload: dict, request) -> None:
    """Procesa un payload de WhatsApp: solo mensajes de texto entrantes."""
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for message in value.get("messages") or []:
                if message.get("type") != "text":
                    continue
                sender = message.get("from")
                text = (message.get("text") or {}).get("body")
                if not sender or not isinstance(text, str):
                    continue
                text = text.strip()
                if not text:
                    continue
                if _rate_limited(sender):
                    await send_message(sender, "Hay demasiadas consultas. Inténtalo en un minuto.")
                    continue
                if text.lower() in ("ayuda", "help", "inicio", "/start", "/help", "hola"):
                    await send_message(sender, HELP_TEXT)
                    continue
                if len(text) > 400:
                    await send_message(sender, "La pregunta es demasiado larga. Prueba con una más corta.")
                    continue
                result = await execute_query(text, request)
                await send_message(sender, format_result(result))
