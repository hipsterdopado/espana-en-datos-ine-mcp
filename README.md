# España en datos

**Demo pública:** <https://espana-en-datos-5q8.pages.dev> · Backend en Render Free:
la primera consulta tras un periodo sin tráfico puede tardar alrededor de un minuto
mientras el servicio despierta; los ejemplos precargados se ven al instante desde Pages.

[Capacidades verificadas y límites](docs/capacidades-v2.md) · [Línea base y regresiones](docs/linea-base-v2.md) · [Plan para terminar la V2 y desplegar](docs/plan-terminar-v2-desplegar.md)

Explorador en español de estadísticas oficiales del INE. Cada resultado muestra las observaciones, la tabla oficial, los filtros, el periodo y la traza de las cinco herramientas MCP. Incluye gráficos, exportaciones CSV y PNG, y un resumen con fuente para compartir.

![Vista de escritorio de España en datos](docs/escritorio.png)

[Captura móvil](docs/movil.png) · [Guion y borradores para LinkedIn](docs/portfolio.md) · [Evaluación](docs/evaluacion.md) · [Lista de verificación](docs/verificacion.md)

## Ejecutar en local

Con Docker y conexión al INE:

```sh
docker build -t espana-en-datos .
docker run --rm -p 3000:3000 espana-en-datos
```

Abre <http://localhost:3000>. Puedes usar los diecinueve ejemplos fechados mientras se inicia el proceso. Pulsa **Consultar** para consultar el INE en vivo. `GET /health` comprueba la disponibilidad del MCP al arrancar mediante una negociación y un listado de herramientas.

Para desarrollar con Python 3.12:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt \
  "ine-mcp @ git+https://github.com/es-ine/mcp.git@36cba9cd601a14de1853b8f3fa6a58d87f646609"
cp .env.example .env
python -m uvicorn app.main:app --env-file .env --port 3000 --no-access-log
```

Puedes cambiar `INE_MCP_COMMAND` por la ruta absoluta de `ine-mcp`. Las variables de caché, tiempo máximo y concurrencia están en `.env.example`. El cliente abre un subproceso por consulta y evita reintentos de extracción. El límite se aplica a la IP que recibe ASGI. Detrás de un proxy inverso, configura las direcciones de confianza de Uvicorn si necesitas distinguir clientes.

### Indicadores curados

| Dominio | Indicador | Tabla nacional | Tabla autonómica |
| --- | --- | --- | --- |
| IPC | Variación anual del índice general, serie mensual | [79181](https://www.ine.es/jaxiT3/Tabla.htm?t=79181) | [79182](https://www.ine.es/jaxiT3/Tabla.htm?t=79182) |
| EPA | Tasa de paro, total, serie anual | [72986](https://www.ine.es/jaxiT3/Tabla.htm?t=72986) | [72988](https://www.ine.es/jaxiT3/Tabla.htm?t=72988) |
| Población | Población residente, total, serie trimestral | [59583](https://www.ine.es/jaxiT3/Tabla.htm?t=59583) | [59238](https://www.ine.es/jaxiT3/Tabla.htm?t=59238) |
| Vivienda | Variación anual del IPV general, serie trimestral | [80270](https://www.ine.es/jaxiT3/Tabla.htm?t=80270) | [80270](https://www.ine.es/jaxiT3/Tabla.htm?t=80270) |
| Salarios | Ganancia media anual, total | [28191](https://www.ine.es/jaxiT3/Tabla.htm?t=28191) | [28191](https://www.ine.es/jaxiT3/Tabla.htm?t=28191) |
| PIB | Crecimiento intertrimestral e interanual, serie trimestral (volumen encadenado) | [67822](https://www.ine.es/jaxiT3/Tabla.htm?t=67822) | PIB per cápita, precios corrientes, serie anual: [80110](https://www.ine.es/jaxiT3/Tabla.htm?t=80110) |
| IPCA | Variación anual del índice general, serie mensual (solo nacional) | [67256](https://www.ine.es/jaxiT3/Tabla.htm?t=67256) | — |
| Turismo hotelero | Viajeros y pernoctaciones en hoteles, serie mensual | [2074](https://www.ine.es/jaxiT3/Tabla.htm?t=2074) | [2074](https://www.ine.es/jaxiT3/Tabla.htm?t=2074) |
| Llegadas de turistas | Turistas internacionales con pernoctación, serie mensual | [10823](https://www.ine.es/jaxiT3/Tabla.htm?t=10823) | [10823](https://www.ine.es/jaxiT3/Tabla.htm?t=10823) |
| Ocupados | Ocupados (EPA), total, mujeres y hombres, serie trimestral | [65302](https://www.ine.es/jaxiT3/Tabla.htm?t=65302) | [65302](https://www.ine.es/jaxiT3/Tabla.htm?t=65302) |
| Activos | Activos (EPA), total, mujeres y hombres, serie trimestral | [65293](https://www.ine.es/jaxiT3/Tabla.htm?t=65293) | [65293](https://www.ine.es/jaxiT3/Tabla.htm?t=65293) |
| EPA | Tasa de paro de mujeres y de hombres, serie anual | [72988](https://www.ine.es/jaxiT3/Tabla.htm?t=72988) | [72988](https://www.ine.es/jaxiT3/Tabla.htm?t=72988) |
| Nacimientos | Nacimientos por lugar de residencia de la madre, serie anual | [6507](https://www.ine.es/jaxiT3/Tabla.htm?t=6507) | [6507](https://www.ine.es/jaxiT3/Tabla.htm?t=6507) |
| Defunciones | Defunciones, solo ámbito nacional, serie anual | [58701](https://www.ine.es/jaxiT3/Tabla.htm?t=58701) | — |
| Esperanza de vida | Esperanza de vida al nacer, ambos sexos, serie anual | [27153](https://www.ine.es/jaxiT3/Tabla.htm?t=27153) | [27154](https://www.ine.es/jaxiT3/Tabla.htm?t=27154) |
| Saldo vegetativo | Saldo vegetativo por mil habitantes, serie anual | [1416](https://www.ine.es/jaxiT3/Tabla.htm?t=1416) | [1450](https://www.ine.es/jaxiT3/Tabla.htm?t=1450) |
| Censo | Población según el censo, total, serie anual | [67988](https://www.ine.es/jaxiT3/Tabla.htm?t=67988) | [67988](https://www.ine.es/jaxiT3/Tabla.htm?t=67988) |
| Viviendas del censo | Viviendas según el censo de 2011, total y por tipo | [3457](https://www.ine.es/jaxiT3/Tabla.htm?t=3457) | [3457](https://www.ine.es/jaxiT3/Tabla.htm?t=3457) |
| Indicadores urbanos | Población residente en la ciudad, serie anual | — | — (ciudades: Madrid, Barcelona, Sevilla y Valencia, [69301](https://www.ine.es/jaxiT3/Tabla.htm?t=69301)) |

Los botones abren instantáneas de observaciones reales en `frontend/examples.json`. Cada una conserva la fecha de consulta original. Regenera las instantáneas y las grabaciones de contrato con `python -m evals.record`.

### Planificador LLM opcional (Workers AI o Gemini)

El modo guiado funciona sin clave y es el defecto (`LLM_PROVIDER=none`). El enrutador
determinista resuelve primero; si no resuelve la consulta —ambigua o fuera de sus
patrones, como las frases cortas («IPC noviembre»)— interviene el LLM, que
nunca aporta cifras ni redacta la respuesta.

Con `LLM_PROVIDER=cloudflare`, [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/)
propone un `QueryPlan` en JSON. El backend lo valida contra el esquema estricto, contra la
pregunta (no puede inventar territorios ni años ni sustituir el territorio mencionado por
España) y contra el registro de capacidades verificadas antes de consultar el MCP. Modelo
por defecto: `@cf/meta/llama-3.3-70b-instruct-fp8-fast` (configurable con `CLOUDFLARE_AI_MODEL`; el
`@cf/qwen/qwen3-30b-a3b-fp8` valorado inicialmente consta deprecado desde el 2026-11-20).
Workers AI incluye 10.000 Neurons diarios gratuitos; con este modelo y planes cortos eso
equivale a varios cientos de consultas ambiguas al día. Ante un 429, un timeout
(`LLM_TIMEOUT_SECONDS`, 6 s por defecto), un error HTTP o un plan inválido, la consulta
cae al modo determinista sin romperse. Hace falta un token de Cloudflare con el permiso
**Account → Workers AI → Read** (no sirve un token limitado a Pages) y las variables
`CLOUDFLARE_ACCOUNT_ID` y `CLOUDFLARE_API_TOKEN` en el backend; nunca en el repositorio.
[REST API de Workers AI](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) ·
[Precios y cuota gratuita](https://developers.cloudflare.com/workers-ai/platform/pricing/)

También se mantiene `LLM_PROVIDER=gemini` con `LLM_MODEL` y `GEMINI_API_KEY`: Gemini solo
sugiere una etiqueta de dominio cuando el enrutador no resuelve la consulta y el backend la valida igual.
[Límites oficiales de Gemini](https://ai.google.dev/gemini-api/docs/rate-limits)

## Arquitectura

```mermaid
flowchart LR
    U[Navegador] --> P[Cloudflare Pages]
    P --> C[Ejemplos versionados]
    U -->|Health y consultas HTTPS| A[FastAPI en Render Free]
    A --> R[Recetas y validación]
    R -. plan opcional si hay ambigüedad .-> G[Workers AI / Gemini]
    R -->|stdio, un proceso por consulta| M[MCP oficial del INE]
    M --> I[API pública del INE]
    A --> T[Caché TTL en memoria]
    M --> D[Observaciones y procedencia]
    D --> S[Cálculos deterministas]
    S --> A
    A -->|Respuesta, datos y traza| U
```

El orden del protocolo es operación → catálogo de tablas → dimensiones → valores → observaciones. La extracción usa pares `FK_Variable:Id` obtenidos de los valores del MCP. El backend comprueba la tabla, la operación, el dominio oficial, las categorías y la unidad antes de construir el resultado. La comparación territorial usa periodos en común. La API ofrece `GET /health`, `GET /api/examples`, `GET /api/domains`, `POST /api/query` y `POST /api/verify`.

### Planificador y registro V2

Cada consulta se convierte primero en un `QueryPlan` estricto y después en un `ResolvedQuery` validado contra [`app/capabilities.json`](app/capabilities.json). El registro decide operación, tabla, nivel territorial, desglose, frecuencia, unidad y compatibilidad antes de abrir el proceso MCP. Los identificadores `FK_Variable:Id` nunca proceden del texto ni de un LLM: se forman con la respuesta de valores del MCP y se verifican de nuevo en la extracción.

Además de los siete indicadores totales, el planificador admite únicamente los cruces registrados: IPC de alimentos en España, en cualquier comunidad autónoma y en cualquier provincia; variación mensual del IPC en España y comunidades; paro de menores de 25 años con la misma tabla nacional-autonómica; paro de mujeres de 20 a 24 años en Andalucía; mujeres de 25 años residentes en Madrid; población e IPC de cualquier provincia; vivienda nueva nacional y vivienda de segunda mano en España y comunidades; salario medio de mujeres en Galicia, de hombres en España y comunidades, y mediana salarial en España y comunidades; crecimiento intertrimestral e interanual del PIB en España; PIB per cápita en España y comunidades; e inflación armonizada (IPCA) solo en España, sin desglose autonómico ni eurozona; población según el censo en España y comunidades; viviendas del censo (total y seis tipos en Andalucía, solo 2011); y población residente en las ciudades de Madrid, Barcelona, Sevilla y Valencia. Los rankings sin territorios cubren las 17 comunidades autónomas. Un territorio mencionado nunca se sustituye por España. Sin territorio en la pregunta, el ámbito por defecto es España (media nacional) y la respuesta lo dice siempre en la primera línea y con un aviso explícito. Si el dato no existe para ese territorio, el bot pregunta por el ámbito más cercano que sí lo tiene (provincia, comunidad o España) en vez de responder con otro territorio sin avisar. Los periodos mensuales, trimestrales y anuales se validan sin convertir su frecuencia.

### Análisis, conversación y verificación

El motor calcula último valor, serie, variación absoluta o porcentual, puntos porcentuales, media, mínimo, máximo, ranking e índice base 100. Las comparaciones usan periodos comunes y cada cálculo conserva los identificadores de sus observaciones. El cliente guarda un historial breve de planes validados para seguimientos como «Ahora compáralo con Cataluña», permite editar territorio, nivel, periodo y análisis, volver al plan anterior o reiniciar.

El modo **Verificar afirmación** devuelve `correcta`, `incorrecta`, `imprecisa` o `no_verificable`. La tolerancia es el máximo entre 0,05 unidades y el 0,5 % del valor de referencia; porcentajes y puntos porcentuales se tratan como unidades distintas. CSV, PNG, impresión/PDF y el borrador de LinkedIn se construyen exclusivamente con observaciones, cálculos y fuentes validados.

### Fase 5: producto

La [Fase 5](docs/fase-5.md) añade tres dominios verificados (censo de
población, viviendas del censo de 2011 e indicadores urbanos de cuatro
ciudades), un [explorador del catálogo](docs/explorador.md) que lista
operaciones y tablas en vivo marcadas como no verificadas, [alertas](docs/alertas.md)
de periodo nuevo y de umbral guardadas en fichero (la comprobación
devuelve los avisos sin enviarlos: el envío periódico necesita un
proceso externo), [voz con ElevenLabs](docs/voz.md) (V2.1, condicionada
a cuenta y aprobación) y el [bot de WhatsApp](docs/whatsapp.md) con el
mismo pipeline que el de Telegram. La voz y WhatsApp están
implementadas según la documentación pública de cada proveedor, pero no
verificadas en vivo: no hay claves ni cuentas en este entorno.

## Evaluación

```sh
python -m pytest -q
python -m evals.live
```

**985/985** pruebas reproducibles aprobadas. Incluyen **257 casos** en la matriz V2 de planificación y guardas, contratos oficiales grabados, análisis, seguimientos, verificador, seguridad, estructura accesible del frontend y el planificador Workers AI con HTTP simulado (éxito, JSON inválido, plan rechazado, 429, timeout y falta de credenciales), además de 10 casos de frases cortas resueltas por el planificador con las guardas intactas, los casos de la Fase 1 (variación mensual del IPC, vivienda de segunda mano, salarios de hombres y mediana, provincias, ranking de las 17 CCAA y metadatos) y 18 casos de que el LLM discrimina (España por defecto, pregunta por el ámbito más cercano y memoria conversacional). Las 11 comprobaciones en vivo de la línea base se repitieron y aprobaron en la Fase 1 (15 de diciembre de 2026) y las 13 comprobaciones en vivo de la Fase 3a, incluidos el crecimiento del PIB y la inflación armonizada, permanecen documentadas, verificadas el 15 de diciembre de 2026 con el servidor MCP oficial en el commit `36cba9cd601a14de1853b8f3fa6a58d87f646609` ejecutado desde su código fuente (el binario `ine-mcp` no está instalado en el entorno). [Informe](docs/evaluacion.md)

## Publicar gratis

La configuración está lista para **Cloudflare Pages + Render Free**. La publicación requiere acceso a una cuenta de cada proveedor. El procedimiento, la configuración de CORS, la reversión y la comprobación de coste están documentados. [Guía de despliegue](docs/despliegue.md)

## Bot de Telegram

La demo también se consume desde Telegram sin servicios nuevos: el bot vive
en el mismo FastAPI y se sirve por webhook en `POST /telegram/webhook`,
con el mismo pipeline de consultas que la web. Crear el bot con BotFather,
poner `TELEGRAM_BOT_TOKEN` y `TELEGRAM_WEBHOOK_SECRET` en Render y fijar el
webhook. [Guía del bot](docs/telegram.md)

## Limitaciones

- El servicio gratuito de Render puede detenerse tras 15 minutos sin tráfico y tardar alrededor de un minuto en arrancar. La interfaz y las instantáneas se sirven desde Pages. [Render Free](https://render.com/docs/free)
- El selector cubre los indicadores de la tabla anterior, España y comunidades autónomas, con años completos. Las respuestas declaran el indicador y la interpretación. Un cambio de catálogo o etiquetas del INE puede dejar temporalmente una receta sin datos.
- Los municipios no verificados, predicciones, causalidad y desgloses no presentes en el registro quedan fuera. Los municipios verificados son diez (padrón DPOP) y el alquiler cubre además Ronda y Madrid a nivel municipal. Las comparaciones de dos indicadores distintos se rechazan mientras no exista un contrato explícito de compatibilidad; no se mezclan unidades.
- El contexto conversacional permanece en el navegador y no se guarda en una base de datos. Un seguimiento imposible conserva el último plan válido. En Telegram, el último plan válido o pendiente se guarda en memoria del proceso por chat (nada en disco) y se borra con `/start`; un seguimiento («Madrid», «¿Y en 2023?») continúa la pregunta anterior sin repetirla, y una pregunta nueva no hereda el territorio anterior. Límite conocido: el seguimiento «¿y el mes pasado?» no desplaza el periodo por el enrutador determinista (conserva el periodo anterior); la vía LLM puede intentarlo con la fecha actual ya en el prompt, sin test que lo cubra.
- Una ventana de fechas puede incluir periodos provisionales o incompletos. La tabla muestra el estado publicado por el INE cuando está disponible. Las medias son aritméticas sobre las observaciones recuperadas.
- El planificador opcional está sujeto a la cuota gratuita de Workers AI (10.000 Neurons/día) o de Gemini. Si se agota o falla, la demo sigue en modo determinista; sin LLM, las consultas ambiguas piden concretar el indicador y las frases cortas que el enrutador no entiende se rechazan como antes.

## Atribución y actualización del MCP

Proyecto independiente. Datos del [Instituto Nacional de Estadística](https://www.ine.es/). El [servidor MCP oficial](https://github.com/es-ine/mcp) se instala sin modificaciones y mantiene su [licencia EUPL-1.2](https://github.com/es-ine/mcp/blob/36cba9cd601a14de1853b8f3fa6a58d87f646609/LICENSE.md). El README oficial indica que su endpoint público alojado está pendiente. Para actualizar, revisa el contrato del nuevo commit, cambia `INE_MCP_COMMIT` en el Dockerfile, reinstala el servidor para desarrollo y repite la grabación, las pruebas y la evaluación en vivo. ECharts 5.6.0 se incluye con su licencia Apache 2.0 y su archivo NOTICE.
