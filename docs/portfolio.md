# Material para LinkedIn

## Guion de vídeo · 75 segundos

| Tiempo | Pantalla | Locución |
| --- | --- | --- |
| 0–12 s | Abrir la portada y mostrar el buscador. | «Cuando una respuesta dice que el paro o la población cambiaron, quiero saber de qué tabla salió el dato. Construí España en datos para consultar las estadísticas oficiales del INE y ver su procedencia junto a la respuesta.» |
| 12–27 s | Mostrar Comparar y el seguimiento «Ahora compáralo con Cataluña». | «El plan validado conserva indicador, definición y periodo. Puedo editarlo o volver al anterior sin que un cambio imposible borre el contexto.» |
| 27–42 s | Abrir la tabla oficial. Volver y desplegar «Cómo se ha obtenido». | «Cada consulta pasa por cinco herramientas del MCP oficial del INE. Primero selecciona la operación y la tabla. Después lee las dimensiones, obtiene los valores válidos y solicita las observaciones.» |
| 42–56 s | Verificar una afirmación y abrir Cálculos. | «Python distingue porcentajes de puntos porcentuales y enlaza cada veredicto con observaciones o cálculos identificados.» |
| 56–75 s | Mostrar impresión/PDF, borrador de LinkedIn y evaluación. | «La batería reproducible supera 300 pruebas. El informe conserva pregunta, interpretación, cifras, advertencias, fecha y fuente.» |

## Publicación 1 · El problema

Cuando una IA responde con una cifra oficial, lo primero que quiero comprobar es el periodo, la unidad y la tabla de origen. Una cifra plausible puede venir de una serie distinta o de una publicación anterior.

Construí **España en datos** para hacer esa comprobación en la misma pantalla. Preguntas en español y ves el resultado con gráfico, observaciones, filtros y un enlace directo al INE.

La comparación de población de Madrid y Cataluña es un buen ejemplo para enseñarlo. Se puede abrir la tabla oficial, descargar el CSV o copiar un resumen que conserva la fuente.

## Publicación 2 · La arquitectura

Una consulta sobre la tasa de paro empieza en el catálogo del INE y sigue cinco pasos del MCP oficial. El backend selecciona la operación y la tabla, consulta las dimensiones, resuelve los valores válidos y solo entonces pide las observaciones.

Cada petición abre una sesión aislada. Python comprueba los filtros y calcula las diferencias sobre periodos comunes. La interfaz muestra el recorrido, junto a la fuente y la fecha de consulta.

El frontend es estático y trae ejemplos fechados. La demo recomendada funciona sin claves de LLM.

## Publicación 3 · La evaluación

¿Qué pasa si pido el IPC de España en un año para el que la tabla carece de observaciones? La consulta devuelve «Sin datos».

Probé **España en datos** con **514 pruebas reproducibles**, incluida una matriz V2 de 257 consultas y guardas. Los contratos grabados recorren las cinco herramientas del MCP y las comprobaciones separan planificación, cálculos, conversación, verificación, seguridad e interfaz. Las 11 comprobaciones en vivo de la línea base se repitieron y aprobaron en la Fase 1 (15 de diciembre de 2026) y las 13 comprobaciones en vivo, incluidos el crecimiento del PIB y la inflación armonizada, permanecen documentadas.

El repositorio incluye las preguntas, las respuestas de contrato y los comandos para repetir la evaluación. Ese es el punto que quería enseñar con el proyecto: el origen y los límites de una cifra pueden comprobarse.
