# Alertas de indicadores

«Avísame cuando salga el IPC de diciembre» o «avísame si el paro de
Andalucía baja del 15 %». Las alertas se guardan en un fichero JSON
(`data/alerts.json`, o la ruta de `ALERTS_PATH`), sin base de datos ni
servicio de pago. El fichero está en `.gitignore`: nunca se commitea.

## Condiciones

| Tipo | Parámetros | Cuándo avisa |
| --- | --- | --- |
| `new_period` | — | Cuando el INE publica un periodo nuevo para esa pregunta |
| `threshold` | `direction`: `above` / `below`, `value`: número | Cuando el último valor cruza el umbral en esa dirección |

La pregunta es lenguaje natural y se valida contra el registro de
capacidades al crear la alerta: una pregunta sin cobertura se rechaza
con 422 en vez de guardarse. La primera comprobación fija la referencia
(periodo y valor vistos) **sin avisar**; los avisos llegan solo con
cambios posteriores.

## Endpoints

```sh
# Crear (canal: telegram, whatsapp o web; chat_id opcional)
curl -X POST http://localhost:3000/api/alerts \
  -H 'Content-Type: application/json' \
  -d '{"question": "IPC de España", "condition": {"type": "new_period"}, "channel": "telegram", "chat_id": "123"}'

# Listar y borrar
curl http://localhost:3000/api/alerts
curl -X DELETE http://localhost:3000/api/alerts/<id>

# Evaluar (máximo 5 alertas por llamada, las que llevan más sin comprobar)
curl -X POST http://localhost:3000/api/alerts/check
```

La respuesta de `/api/alerts/check` es `{"checked": n, "due": [...],
"skipped": n, "delivery": "pending"}`. Cada aviso trae `alert_id`,
`question`, `message`, `period`, `value`, `channel` y `chat_id`.

## El envío: diseño, no implementación

`check` evalúa y devuelve los avisos, pero **no envía nada**. El envío
necesita un proceso que lo llame periódicamente y entregue cada aviso
por el canal pedido. El motivo es deliberado: el despliegue gratuito
(Render Free) no tiene cron ni trabajador programado, y esta fase no
inventa un servicio de pago para tenerlo.

Opciones para ese proceso, en orden de preferencia:

1. **Cron externo gratuito** (p. ej. un cron del sistema del usuario o
   un servicio de cron web) que llame cada hora a
   `POST /api/alerts/check` y, por cada aviso, llame al endpoint de
   envío del bot correspondiente (`telegram.send_message` o
   `whatsapp.send_message` del mismo backend). Es el mismo código de
   envío que ya usan los bots; solo falta el programador.
2. **GitHub Actions programada** contra la URL pública del backend,
   con el mismo flujo.
3. **Trabajador en el propio servidor** cuando el despliegue deje de
   ser Render Free.

En los tres casos, el aviso se envía como texto plano con el mismo
formato que las respuestas de los bots, y el `chat_id` guardado en la
alerta identifica al destinatario. Hasta que ese proceso exista, las
alertas se pueden comprobar a mano con `POST /api/alerts/check`.

## Límites

- Máximo 50 alertas guardadas y 5 evaluadas por llamada a `check`.
- Cada evaluación es una consulta al INE (lenta por el arranque del
  MCP); las alertas que fallan se saltan sin perder su referencia.
- Una alerta de umbral solo avisa al **cruzar** el umbral, no mientras
  el valor permanezca al otro lado.
- El `chat_id` de Telegram o WhatsApp lo proporciona quien crea la
  alerta; el backend no lo adivina.
