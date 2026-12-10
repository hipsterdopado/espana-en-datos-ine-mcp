# España en datos V2 — implementación terminada, despliegue pendiente

Estado a 11 de diciembre de 2026: Sprints 1–4 implementados, **337/337** pruebas reproducibles, capturas y documentación actualizadas. No se ha desplegado ni creado ningún recurso externo. El bloque de despliegue se conserva como procedimiento pendiente de aprobación explícita y confirmación de coste cero.

## Punto de partida

- Código base: `espana-en-datos-v2-fases-0-1-corregido.zip`.
- Fases 0 y 1 cerradas: línea base, matriz de capacidades, registro `app/capabilities.json`, evidencia oficial en `evals/` y 13 contratos de descubrimiento.
- Sprints 1–4 implementados: planificación, análisis, conversación, verificador, informes, evaluación y endurecimiento. Suite reproducible: **337/337**.
- La interfaz pública sigue siendo el MVP de cinco indicadores totales.
- Todavía no hay despliegue. No publicar ni crear recursos externos sin aprobación explícita de Fran.

## Decisión de alcance para cerrar la V2

Entran solo capacidades con observaciones verificadas o con un contrato adicional breve antes de exponerlas:

1. Cinco indicadores totales actuales.
2. IPC de alimentos y bebidas no alcohólicas.
3. Paro de menores de 25 años, declarado con esa definición exacta.
4. Paro de mujeres de 20 a 24 años donde el cruce se verifique.
5. Población por sexo y edad simple en combinaciones verificadas.
6. Población provincial e IPC provincial anual, exigiendo nivel territorial explícito.
7. Vivienda nueva; segunda mano solo si se añade su contrato de extracción.
8. Salario medio por sexo, declarando que Ceuta y Melilla no están en la tabla salarial verificada.

Quedan fuera de la V2: municipios, predicciones, causalidad, cobertura indiscriminada del catálogo, registro de usuarios, pagos, alertas, publicación automática y base de datos persistente. La voz con ElevenLabs es V2.1 salvo aprobación expresa de cuenta, cuota y coste.

## Sprint 1 — Planificador, validación y ejecución

Objetivo: que las capacidades verificadas se puedan consultar sin romper el MVP.

1. Mover el registro de capacidades a código de aplicación versionado, conservando la evidencia en `evals/`.
2. Definir modelos Pydantic `QueryPlan`, `ResolvedQuery`, `AnalysisResult` y `ClaimVerdict`.
3. Implementar planificador determinista para indicador, territorio, nivel territorial, desglose, periodo, comparación y ranking.
4. Validar cada plan contra el registro: dominio, tabla, dimensiones, valores, frecuencia, unidad y compatibilidad.
5. Ejecutar el MCP oficial en orden por indicador, con aislamiento por consulta, timeout, concurrencia limitada y caché por plan resuelto.
6. Normalizar periodos mensuales, trimestrales y anuales sin convertirlos silenciosamente.
7. Mantener modo sin LLM. Gemini, si se activa, solo propone JSON de plan; nunca genera cifras, identificadores ni URLs.
8. Rechazar o pedir aclaración ante ambigüedad, territorio no cubierto, desglose no verificado, predicción o año futuro.

Puerta de salida:

- Las 87 pruebas actuales siguen pasando o tienen equivalente.
- Cada capacidad pública tiene contrato reproducible.
- Ningún plan inválido llega al MCP.

## Sprint 2 — Análisis y conversación

Objetivo: pasar de explorador a analista verificable.

1. Motor determinista: último valor, serie, variación absoluta, variación porcentual, puntos porcentuales, media, máximo, mínimo, ranking e índice base 100.
2. Comparación territorial y temporal solo sobre periodos comunes.
3. Comparación de dos indicadores solo con compatibilidad declarada y unidades separadas cuando no sean equivalentes.
4. Contexto conversacional en cliente: último plan validado, historial breve, cambios por turno y botón de reinicio.
5. Seguimientos mínimos: añadir o sustituir territorio, cambiar periodo, añadir desglose verificado, convertir a ranking o índice, volver al plan anterior.
6. Si un seguimiento es imposible, conservar el contexto anterior y explicar el límite.

Puerta de salida:

- «Paro juvenil en Andalucía frente a España» y «Ahora compáralo con Cataluña» conservan indicador, definición y periodo.
- Toda cifra del texto existe en observaciones o cálculos identificados.

## Sprint 3 — Verificador, interfaz e informes

Objetivo: función diferenciadora y demo comprensible en menos de un minuto.

1. Verificador de afirmaciones con veredictos `correcta`, `incorrecta`, `imprecisa` y `no_verificable`.
2. Tolerancia documentada por redondeo y unidad; distinguir porcentaje de puntos porcentuales.
3. Interfaz con modos **Consultar**, **Comparar** y **Verificar afirmación**.
4. Interpretación activa visible y editable con controles estructurados.
5. Gráfico, tabla, cálculos, advertencias metodológicas, fuente oficial y traza MCP.
6. Exportaciones CSV y PNG, vista imprimible/PDF y borrador de LinkedIn generado desde campos validados.
7. Estados claros: cargando, backend despertando, ambigüedad, sin datos, error parcial, cuota LLM agotada y capacidad no cubierta.
8. Accesibilidad básica: teclado, foco visible, etiquetas, contraste y alternativa textual al gráfico.

Puerta de salida:

- Una persona nueva entiende qué se consultó sin abrir la traza.
- El informe conserva pregunta, interpretación, cifras, cálculos, advertencias, fecha y fuentes.

## Sprint 4 — Evaluación y endurecimiento

Objetivo: demostrar seguridad, no solo funcionamiento.

1. Ampliar la evaluación reproducible a al menos 200 casos: consultas directas, desgloses, comparaciones, rankings, índice base 100, seguimientos, ambigüedad, no cobertura, predicciones, invención inducida y verificación de afirmaciones.
2. Separar pruebas con grabaciones, evaluación en vivo contra el INE y evaluación del planificador LLM si se activa.
3. Comprobar automáticamente plan, filtros, orden MCP, observaciones, cálculos, fuente, unidad, periodo, advertencias y cifras del texto.
4. Revisar secretos, CORS, límites por IP, tamaño de respuesta, timeouts y errores parciales.
5. Actualizar README, matriz de capacidades, limitaciones, capturas, diagrama, guion de vídeo de 60-90 segundos y tres borradores de LinkedIn.

Puerta de salida:

- Casos críticos de invención, sustitución silenciosa y predicción: 100 % correctos.
- Fallos restantes listados con impacto y mitigación.

## Despliegue gratuito

Arquitectura: frontend estático en Cloudflare Pages y backend Docker FastAPI en Render Free, con el MCP oficial del INE por `stdio` dentro del contenedor.

### Antes de desplegar

1. Verificar condiciones y límites vigentes de Cloudflare Pages y Render Free.
2. Confirmar que no se crea ningún recurso de pago ni se activa plan con coste.
3. Preparar repositorio o paquete final sin secretos.
4. Dejar `LLM_PROVIDER=none` por defecto en la demo recomendada.
5. Pedir aprobación explícita a Fran para crear los recursos en sus cuentas.

### Orden de despliegue

1. Desplegar backend en Render Free desde `render.yaml`.
2. Configurar variables: `SERVE_FRONTEND=0`, `LLM_PROVIDER=none`, `CACHE_TTL`, `RATE_PER_MINUTE`, `CONCURRENT_QUERIES`, `QUERY_TIMEOUT` y `CORS_ORIGINS` provisional.
3. Comprobar `/health`, arranque en frío y una consulta real contra el INE.
4. Poner la URL HTTPS de Render en `frontend/config.js` como `API_BASE`.
5. Desplegar frontend en Cloudflare Pages.
6. Restringir `CORS_ORIGINS` al dominio final de Cloudflare Pages y redeplegar backend si hace falta.
7. Verificar desde navegador limpio: ejemplos precargados, backend despertando, consulta con desglose, seguimiento, verificador, CSV, PNG, informe y modo sin LLM.
8. Documentar URL pública, fecha, límites gratuitos observados y procedimiento de reversión.

### Reversión

- Frontend: volver al despliegue anterior en Cloudflare Pages.
- Backend: volver al commit o imagen anterior en Render.
- Si Render Free deja de ser viable, no migrar a pago sin aprobación; evaluar Koyeb Free o Cloud Run solo tras revisar tarjeta, cuota y riesgo de coste.

## Cierre y portfolio

1. Publicar demo solo tras verificación en frío y en caliente.
2. Añadir al README arquitectura, cobertura real, evaluación y limitaciones.
3. Preparar capturas de consulta, seguimiento y verificación.
4. Grabar vídeo corto y dejar tres borradores de LinkedIn listos para revisión de Fran.
5. No publicar en LinkedIn automáticamente.

## Primera tarea inmediata

Ejecutar el Sprint 1 sobre `espana-en-datos-v2-fases-0-1-corregido.zip`: registro de capacidades en aplicación, `QueryPlan`, validador determinista y ejecución MCP de capacidades candidatas, manteniendo la suite en verde.
