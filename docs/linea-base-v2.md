# Línea base de V2

El directorio original contenía **65 pruebas**, todas aprobadas. El plan describe un ZIP corregido con 72 que no estaba disponible en esta ejecución. Se trabajó en una copia separada y se conservó el proyecto y ZIP originales.

Se añadieron primero siete pruebas de regresión. Seis reprodujeron fallos del código disponible: destinos no cubiertos aceptados en silencio, predicciones, años futuros e interpretación de «desde AAAA» como un solo año. Tras la corrección, aprobaron **72/72**. Una prueba adicional cubre el final del intervalo abierto cuando el año actual aún carece de observaciones publicadas. El resultado actual incluye 13 pruebas de contrato de descubrimiento y queda en **86/86**.

## API y entorno

| Ruta | Uso |
| --- | --- |
| `GET /health` | Estado del backend y disponibilidad del MCP al inicio |
| `GET /api/examples` | Cinco instantáneas oficiales versionadas, disponibles también como archivos estáticos |
| `GET /api/domains` | Cinco recetas públicas de indicadores totales |
| `POST /api/query` | Recibe `{"question":"…"}` y devuelve interpretación, respuesta, datos, fuente y traza |

`LLM_PROVIDER=none` mantiene el modo guiado sin clave. La clasificación Gemini del MVP usa `LLM_MODEL` y `GEMINI_API_KEY` cuando se habilita expresamente. `INE_MCP_COMMAND` define el servidor local por stdio. `CORS_ORIGINS` limita orígenes, `SERVE_FRONTEND` controla el montaje estático y `CACHE_TTL`, `RATE_PER_MINUTE`, `CONCURRENT_QUERIES` y `QUERY_TIMEOUT` fijan los límites del backend. Los valores de ejemplo están en `.env.example`.

```sh
python -m pytest -q
```

Los 65 casos originales incluyen el contrato de las cinco recetas, el endpoint, el modo guiado y las instantáneas. El frontend original se conserva para el arranque en frío. La fase de descubrimiento no cambia las dimensiones públicas. La publicación y la voz requieren aprobación explícita.

## Comprobaciones de salida

- [x] Línea base original ejecutada y conservada.
- [x] Regresiones de territorios, predicciones e intervalos abiertos cubiertas.
- [x] Suite final de la copia V2 aprobada, 86/86.
- [x] Evaluación en vivo del MVP aprobada, 11/11.
- [x] Descubrimiento oficial, 13/13 contratos con observaciones para las combinaciones documentadas.
- [x] Matriz de capacidades, límites y registro con evidencias reproducibles.
- [ ] Planificación estructurada, conversación, verificador e interfaz. Corresponden a fases posteriores.
