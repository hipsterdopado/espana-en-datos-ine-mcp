# España en datos · Fase 5 (producto)

Fase 5 del plan priorizado: alertas, modo explorador del catálogo, voz
con ElevenLabs (V2.1), bot de WhatsApp, indicadores urbanos y censos.
Rama `feat/fase-5-producto`, sobre `main` en `aea2bd3`. Sin despliegue:
todo el trabajo es local hasta que Fran lo revise.

## Lo implementado y verificado en vivo

Tres dominios nuevos por el camino habitual (caso en
`evals/discover.py`, evidencia grabada en vivo, entrada en
`app/capabilities.json`, receta, ejemplos en el planificador, preguntas
en `evals/questions.yaml` y tests). La evidencia suma **26 casos**
(13 anteriores + 13 nuevos) en `evals/capabilities-evidence.json.gz`,
y los ejemplos y grabaciones de contrato se regeneraron en vivo con
`python -m evals.record` (8 dominios).

| Dominio | Operación / tabla | Qué cubre | Verificado en vivo |
| --- | --- | --- | --- |
| Censo de población | CENSOP · 67988 | Población total, España y 17 CCAA, anual (2021–2026) | Andalucía 2024: 8.631.862 personas |
| Viviendas del censo | CENSOPV · 3457 | Total de viviendas, España y CCAA; los 6 tipos verificados en Andalucía | Andalucía, viviendas principales: 3.087.222 (solo hay datos de 2011) |
| Indicadores urbanos | UA · 69301 | Población residente de Madrid, Barcelona, Sevilla y Valencia | Madrid 2025: 3.477.497 personas |

Advertencias de compatibilidad: el censo (CENSOP) no se mezcla con la
Estadística Continua de Población (ECP); las viviendas del censo solo
tienen el año 2011; los indicadores urbanos cubren 113 ciudades y
**Ronda no figura entre ellas**, así que la pregunta por Ronda se
rechaza con un límite explícito. Las ciudades solo son territorio
válido para lo urbano; en los demás dominios se rechazan sin
sustituirlas por la comunidad.

Además se cerró un hueco preexistente del enrutador: un nombre propio
sin preposición («tiene Ronda») caía silenciosamente a España; ahora
se rechaza como ambiguo. Hay tests de regresión para ello.

## Explorador del catálogo

`GET /api/explorer/operations`, `/operations/{id}/tables`,
`/tables/{id}/groups`, `/tables/{id}/values` y
`POST /api/explorer/tables/{id}/data`. Lista operaciones, tablas,
variables, valores y observaciones del MCP en vivo, con el orden de
pasos 1→5 en una sesión. Todo va marcado como `verified: false` y con
una advertencia: sirve para descubrir qué publica el INE, no para
afirmar cifras. Ningún dato explorado alimenta respuestas, cálculos ni
el verificador. Ver [explorador](explorador.md).

## Alertas

Suscripciones en un fichero JSON (`data/alerts.json`, configurable con
`ALERTS_PATH`), sin base de datos nueva. Condiciones: periodo nuevo
(«avísame cuando salga el IPC de diciembre») y umbral («el paro de
Andalucía baja del 15 %»). `POST /api/alerts/check` evalúa (máximo 5
por llamada) y devuelve los avisos **sin enviarlos**: el envío
periódico por Telegram o WhatsApp necesita un proceso externo, porque
en Render Free no hay cron. Ver [alertas](alertas.md).

## Voz con ElevenLabs (V2.1)

`POST /api/voice/ask` transcribe con Scribe y responde con el mismo
pipeline; `POST /api/voice/speak` sintetiza solo el resumen de un
resultado ya validado. Sin `ELEVENLABS_API_KEY` o
`ELEVENLABS_VOICE_ID` los endpoints devuelven 503 y la consulta
escrita sigue disponible. El contrato con la API de ElevenLabs está
implementado según su documentación pública, pero **no verificado en
vivo**: no hay clave ni cuenta de ElevenLabs en este entorno. Ver
[voz](voz.md).

## WhatsApp

`GET /whatsapp/webhook` (verificación de Meta) y
`POST /whatsapp/webhook` (firma HMAC-SHA256 con
`WHATSAPP_APP_SECRET`), con el mismo pipeline que Telegram: mismo
límite por remitente, mismo formato de respuesta y misma fuente. El
contrato con la Graph API está implementado según la documentación
pública de Meta, pero **no verificado en vivo**: no hay app de Meta ni
número de WhatsApp Business en este entorno. Ver
[whatsapp](whatsapp.md).

## Lo que quedó como diseño documentado (y por qué)

- **Envío de alertas**: requiere un programador externo que llame a
  `/api/alerts/check` y entregue los avisos. No se inventó un
  servicio de pago ni un cron en Render Free (no existe en el plan
  gratuito). El diseño está en [alertas](alertas.md).
- **Voz y WhatsApp en producción**: necesitan cuentas y claves que
  solo Fran puede crear y aprobar (ElevenLabs, app de Meta). El código
  está listo y probado con respuestas simuladas; la verificación en
  vivo con la cuenta real queda pendiente de esa aprobación.
- **Indicadores urbanos más allá de la población residente** (edad
  mediana, proporciones por edad, etc.) y **censo por sexo**: las
  tablas los ofrecen, pero no tienen contrato verificado en esta fase
  y el enrutador los rechaza con un mensaje explícito.
- **Población por municipio (Ronda)**: es Fase 2, no Fase 5. El censo
  de viviendas por municipio (tabla 3456) se exploró en vivo, pero no
  se convirtió en capacidad: el modelo de territorios del bot no cubre
  municipios y generalizarlo es trabajo de la Fase 2.

## Endpoints nuevos

| Endpoint | Qué hace |
| --- | --- |
| `GET /api/explorer/operations` | Operaciones del catálogo (en vivo, sin verificar) |
| `GET /api/explorer/operations/{id}/tables` | Tablas de una operación |
| `GET /api/explorer/tables/{id}/groups` | Variables de una tabla |
| `GET /api/explorer/tables/{id}/values` | Valores de una variable |
| `POST /api/explorer/tables/{id}/data` | Vista previa de observaciones (sin validar) |
| `GET /api/alerts` · `POST /api/alerts` · `DELETE /api/alerts/{id}` | Gestión de alertas |
| `POST /api/alerts/check` | Evalúa alertas y devuelve avisos pendientes |
| `GET /api/voice/status` | Si la voz está configurada (sin exponer secretos) |
| `POST /api/voice/ask` | Pregunta por voz (audio, máx. 5 MB) |
| `POST /api/voice/speak` | Sintetiza el resumen de un resultado validado |
| `GET /whatsapp/webhook` | Verificación del webhook de Meta |
| `POST /whatsapp/webhook` | Mensajes entrantes de WhatsApp |

## Pruebas

```sh
python -m pytest -q            # suite completa (477 pruebas)
python -m evals.discover       # regenera la evidencia en vivo (26 casos)
python -m evals.record         # regenera ejemplos y grabaciones en vivo
```

Sin secretos en el repositorio: las claves de ElevenLabs, Meta y
Telegram solo viven en variables de entorno. El fichero de alertas
(`data/`) está en `.gitignore`.
