# Informe de evaluación reproducible

Ejecución del 10 de diciembre de 2026. Python 3.12, SDK MCP 2.3.0 y servidor oficial fijado en `36cba9cd601a14de1853b8f3fa6a58d87f646609`. Las consultas se ejecutaron sin clave Gemini.

| Ejecución | Aprobadas | Alcance |
| --- | ---: | --- |
| Preguntas de contrato grabadas | 5/5 | Una por dominio con las cinco llamadas, argumentos, filtros, fuente, observaciones y cálculos |
| Preguntas de interpretación | 45/45 | Selección de dominio, territorio y periodo mediante las recetas |
| Preguntas ambiguas o fuera de alcance | 10/10 | Aclaraciones y rechazo de solicitudes de invención |
| Pruebas adicionales | 5/5 | Sin datos, unidad incompatible, procedencia de caché, límite por IP y signo de decimales negativos |
| Regresiones V2 | 9/9 | Sin sustitución territorial, predicción, futuro e intervalo abierto |
| Contratos de capacidades | 13/13 | Cinco llamadas oficiales, tabla, filtros, unidad, frecuencia, URL y observaciones |
| Planificador Sprint 1 | 27/27 | Modelos, capacidades candidatas, cobertura, frecuencia, rechazo previo y orden MCP |
| Consultas al MCP en vivo | 11/11 | Cinco ejemplos, cinco variantes nacionales o autonómicas y un periodo sin datos |

Ejecuta `python -m pytest -q` para repetir las 114 pruebas locales. Con el servidor MCP instalado y acceso a Internet, `python -m evals.live` vuelve a consultar el INE. `python -m evals.record` actualiza las cinco instantáneas y las grabaciones. Comprueba los cambios de respuesta antes de publicar una nueva versión de la caché.

En vivo se comprobó IPC de España y Madrid, paro de España y Andalucía, población de Madrid y Cataluña y total nacional, IPV de España y Cataluña y salarios de España y Galicia. La consulta del IPC en 1900 completó las cinco llamadas y devolvió el estado sin datos.

En Chromium de escritorio y móvil se verificaron los ejemplos, la consulta al INE, la aclaración ante una pregunta ambigua, la tabla, la traza, las descargas, el portapapeles y la carga con `/health` pendiente. La validación en navegador usa la vista previa local. El arranque en frío de Render requiere repetir el escenario una vez publicado.
