# Material para LinkedIn

## Guion de vídeo · 75 segundos

| Tiempo | Pantalla | Locución |
| --- | --- | --- |
| 0–12 s | Abrir la portada y mostrar el buscador. | «Cuando una respuesta dice que el paro o la población cambiaron, quiero saber de qué tabla salió el dato. Construí España en datos para consultar las estadísticas oficiales del INE y ver su procedencia junto a la respuesta.» |
| 12–27 s | Pulsar Población y mostrar el ejemplo de Madrid y Cataluña. | «Este ejemplo compara la población residente de Madrid y Cataluña en 2024. Puedo ver la evolución, la tabla de observaciones y qué filtros se aplicaron.» |
| 27–42 s | Abrir la tabla oficial. Volver y desplegar «Cómo se ha obtenido». | «Cada consulta pasa por cinco herramientas del MCP oficial del INE. Primero selecciona la operación y la tabla. Después lee las dimensiones, obtiene los valores válidos y solicita las observaciones.» |
| 42–56 s | Abrir Cálculos, descargar el PNG y copiar el resumen. | «Python calcula las diferencias sobre periodos comparables. Desde el resultado puedo descargar los datos o el gráfico y copiar un resumen que conserva la fuente.» |
| 56–75 s | Mostrar el informe y volver a la portada. | «La evaluación combina preguntas de interpretación, respuestas grabadas del INE y consultas en vivo. También prueba qué ocurre cuando falta información. Los ejemplos guardados siguen disponibles mientras arranca el backend.» |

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

Probé **España en datos** con 60 preguntas sobre cinco dominios. Cinco recorren el contrato completo con respuestas grabadas del MCP. El resto comprueba decisiones de interpretación, aclaraciones y peticiones fuera de cobertura. Añadí 11 comprobaciones en vivo, entre ellas la del periodo sin datos.

El repositorio incluye las preguntas, las respuestas de contrato y los comandos para repetir la evaluación. Ese es el punto que quería enseñar con el proyecto: el origen y los límites de una cifra pueden comprobarse.
