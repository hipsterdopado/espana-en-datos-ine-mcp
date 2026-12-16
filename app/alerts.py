"""Alertas de indicadores (Fase 5, mecánica J).

Persistencia con lo que el proyecto ya tiene: un fichero JSON junto al
código, sin base de datos ni servicio de pago. Cada alerta guarda una
pregunta en lenguaje natural (el mismo pipeline que la web y los bots),
una condición y el último dato visto.

Condiciones:
- ``new_period``: avisa cuando el INE publica un periodo nuevo para esa
  pregunta (p. ej. el IPC de diciembre).
- ``threshold``: avisa cuando el último valor cruza un umbral (por
  encima o por debajo), p. ej. «el paro de Andalucía baja del 15 %».

``POST /api/alerts/check`` evalúa las alertas y devuelve las que deben
notificarse; no envía nada por sí mismo. El envío necesita un proceso
que llame a ese endpoint periódicamente y entregue el aviso por el canal
pedido (Telegram o WhatsApp): en Render Free no hay cron, así que ese
proceso queda documentado en ``docs/alertas.md`` y no se finge aquí.
La primera comprobación fija la referencia sin avisar.
"""

import json
import os
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]

MAX_ALERTS = 50
MAX_CHECK_PER_CALL = 5


def _path() -> Path:
    configured = os.getenv("ALERTS_PATH", "").strip()
    if configured:
        return Path(configured)
    return ROOT / "data" / "alerts.json"


class AlertCondition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: str = Field(pattern=r"^(new_period|threshold)$")
    direction: str | None = Field(default=None, pattern=r"^(above|below)$")
    value: float | None = None

    @model_validator(mode="after")
    def coherent_condition(self):
        if self.type == "threshold":
            if self.direction is None or self.value is None:
                raise ValueError("Un umbral necesita dirección y valor.")
        elif self.direction is not None or self.value is not None:
            raise ValueError("La condición de periodo nuevo no admite umbral.")
        return self


class AlertCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(min_length=3, max_length=400)
    condition: AlertCondition = AlertCondition(type="new_period")
    channel: str = Field(default="telegram", pattern=r"^(telegram|whatsapp|web)$")
    chat_id: str | None = Field(default=None, max_length=64)


class Alert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    condition: AlertCondition
    channel: str
    chat_id: str | None = None
    created_at: str
    last_seen_period: str | None = None
    last_seen_value: float | None = None
    last_checked_at: str | None = None


def _load() -> list[dict]:
    path = _path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return []
    return data if isinstance(data, list) else []


def _save(alerts: list[dict]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name, dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(alerts, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def list_alerts() -> list[Alert]:
    return [Alert.model_validate(item) for item in _load()]


def create_alert(body: AlertCreate) -> Alert:
    alerts = _load()
    if len(alerts) >= MAX_ALERTS:
        raise ValueError(f"Hay un máximo de {MAX_ALERTS} alertas.")
    alert = Alert(
        id=uuid.uuid4().hex[:12],
        question=body.question,
        condition=body.condition,
        channel=body.channel,
        chat_id=body.chat_id,
        created_at=datetime.now(UTC).isoformat(),
    )
    alerts.append(alert.model_dump(mode="json"))
    _save(alerts)
    return alert


def delete_alert(alert_id: str) -> bool:
    alerts = _load()
    remaining = [item for item in alerts if item.get("id") != alert_id]
    if len(remaining) == len(alerts):
        return False
    _save(remaining)
    return True


def _latest(table: list[dict]) -> dict | None:
    if not table:
        return None
    return max(table, key=lambda row: (row["period"], row["territory"]))


def _crossed(condition: AlertCondition, previous: float | None, current: float) -> bool:
    if previous is None or condition.value is None:
        return False
    if condition.direction == "above":
        return previous < condition.value <= current
    return previous > condition.value >= current


def _evaluate(alert: Alert, result: dict) -> dict | None:
    """Devuelve el aviso si la condición se cumple, o None.

    No modifica la alerta: el llamador actualiza la referencia después.
    """
    latest = _latest(result.get("table") or [])
    if result.get("status") != "ok" or latest is None:
        return None
    period, value = latest["period"], float(latest["value"])
    if alert.condition.type == "new_period":
        if alert.last_seen_period is not None and period != alert.last_seen_period:
            return {"alert_id": alert.id, "question": alert.question,
                    "message": f'Nuevo dato para «{alert.question}»: {period}.',
                    "period": period, "value": value,
                    "channel": alert.channel, "chat_id": alert.chat_id}
        return None
    if _crossed(alert.condition, alert.last_seen_value, value):
        direction = "por encima de" if alert.condition.direction == "above" else "por debajo de"
        return {"alert_id": alert.id, "question": alert.question,
                "message": (f'«{alert.question}» ha cruzado el umbral: {value} '
                            f'{direction} {alert.condition.value} ({period}).'),
                "period": period, "value": value,
                "channel": alert.channel, "chat_id": alert.chat_id}
    return None


async def check_alerts(execute_query, request) -> dict:
    """Evalúa las alertas pendientes (máximo 5 por llamada, las más antiguas).

    ``execute_query`` es el pipeline de ``app.main``; se inyecta para poder
    probarlo sin el MCP. Devuelve lo comprobado y los avisos pendientes de
    envío, y actualiza la referencia de cada alerta evaluada.
    """
    stored = _load()
    if not stored:
        return {"checked": 0, "due": [], "skipped": 0}
    ordered = sorted(stored, key=lambda item: item.get("last_checked_at") or "")
    pending, skipped = ordered[:MAX_CHECK_PER_CALL], ordered[MAX_CHECK_PER_CALL:]
    due, now = [], datetime.now(UTC).isoformat()
    for item in pending:
        alert = Alert.model_validate(item)
        try:
            result = await execute_query(alert.question, request)
        except Exception:
            continue
        notice = _evaluate(alert, result)
        if notice is not None:
            due.append(notice)
        latest = _latest(result.get("table") or []) if result.get("status") == "ok" else None
        if latest is not None:
            item["last_seen_period"] = latest["period"]
            item["last_seen_value"] = float(latest["value"])
        item["last_checked_at"] = now
    _save(stored)
    return {"checked": len(pending), "due": due, "skipped": len(skipped)}
