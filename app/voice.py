"""Voz con ElevenLabs (Fase 5, V2.1 condicionada).

La voz transcribe la pregunta y la envía al mismo planificador, y la
respuesta hablada resume solo campos validados de ``AnalysisResult``.
La voz nunca introduce cifras ni filtros distintos de los mostrados, y
desactivar ElevenLabs no degrada el núcleo escrito.

Condicionada a cuenta, cuota y aprobación: sin ``ELEVENLABS_API_KEY``
(o sin ``ELEVENLABS_VOICE_ID`` para la síntesis) los endpoints devuelven
503 ``voice_unavailable`` y la consulta escrita sigue disponible. No se
graban ni almacenan audios por defecto.

Los contratos con la API de ElevenLabs (Speech-to-Text con Scribe y
Text-to-Speech) están implementados según su documentación pública, pero
**no verificados en vivo en esta fase**: no hay clave ni cuenta de
ElevenLabs disponible en el repositorio ni en este entorno. Ver
``docs/voz.md``.
"""

import logging
import os

import httpx

LOGGER = logging.getLogger(__name__)
ELEVENLABS_API = "https://api.elevenlabs.io/v1"
STT_MODEL = "scribe_v2"
TTS_MODEL = "eleven_multilingual_v2"
MAX_SPOKEN_CHARS = 600
MAX_AUDIO_BYTES = 5_000_000


class VoiceUnavailable(RuntimeError):
    """ElevenLabs no está configurado (falta clave o voz)."""


class VoiceError(RuntimeError):
    """ElevenLabs devolvió un error o una respuesta inesperada."""


def status() -> dict:
    """Configuración de voz sin exponer ningún secreto."""
    return {
        "enabled": bool(os.getenv("ELEVENLABS_API_KEY", "").strip()
                        and os.getenv("ELEVENLABS_VOICE_ID", "").strip()),
        "stt_configured": bool(os.getenv("ELEVENLABS_API_KEY", "").strip()),
        "tts_configured": bool(os.getenv("ELEVENLABS_API_KEY", "").strip()
                               and os.getenv("ELEVENLABS_VOICE_ID", "").strip()),
    }


def spoken_summary(result: dict) -> str:
    """Resumen hablado construido solo desde el resultado validado.

    Solo usa ``answer`` e ``interpretation`` del ``AnalysisResult``: la
    voz no redacta cifras ni conclusiones propias.
    """
    answer = str(result.get("answer") or "").strip()
    interpretation = str(result.get("interpretation") or "").strip()
    text = " ".join(part for part in (answer, interpretation) if part)
    if len(text) > MAX_SPOKEN_CHARS:
        text = text[:MAX_SPOKEN_CHARS].rsplit(" ", 1)[0] + "."
    return text


async def _elevenlabs_post(url: str, **kwargs):
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, **kwargs)
    except httpx.HTTPError as exc:
        raise VoiceError(f"No se pudo contactar con ElevenLabs: {type(exc).__name__}") from exc
    if response.status_code == 401:
        raise VoiceError("La clave de ElevenLabs no es válida.")
    if response.status_code == 429:
        raise VoiceError("Cuota de ElevenLabs agotada.")
    if response.status_code >= 400:
        raise VoiceError(f"ElevenLabs devolvió HTTP {response.status_code}.")
    return response


async def transcribe(audio: bytes, filename: str = "pregunta.webm") -> str:
    """Transcribe un audio con Scribe. Devuelve solo el texto."""
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise VoiceUnavailable("La voz no está configurada: falta ELEVENLABS_API_KEY.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise VoiceError("El audio supera los 5 MB.")
    response = await _elevenlabs_post(
        f"{ELEVENLABS_API}/speech-to-text",
        headers={"xi-api-key": key},
        files={"file": (filename, audio)},
        data={"model_id": STT_MODEL},
    )
    payload = response.json()
    text = str(payload.get("text") or "").strip()
    if not text:
        raise VoiceError("ElevenLabs no devolvió transcripción.")
    return text


async def speak(text: str) -> bytes:
    """Sintetiza un texto ya validado. Devuelve audio MP3."""
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    voice_id = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
    if not key or not voice_id:
        raise VoiceUnavailable("La voz no está configurada: faltan ELEVENLABS_API_KEY o ELEVENLABS_VOICE_ID.")
    if not text.strip():
        raise VoiceError("No hay texto que sintetizar.")
    response = await _elevenlabs_post(
        f"{ELEVENLABS_API}/text-to-speech/{voice_id}",
        headers={"xi-api-key": key, "Content-Type": "application/json"},
        json={"text": text, "model_id": TTS_MODEL, "output_format": "mp3_44100_128"},
    )
    if not response.content:
        raise VoiceError("ElevenLabs no devolvió audio.")
    return response.content
