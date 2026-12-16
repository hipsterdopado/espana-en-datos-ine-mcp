# España en datos V2 · Capacidades verificadas

Fases 0 y 1, con consultas al MCP oficial el 10 de diciembre de 2026 (Fase 0) y el 15 de diciembre de 2026 (Fase 1). **Candidata** significa que el MCP devolvió observaciones con esos filtros y que la capacidad puede pasar al diseño del planificador. La aplicación sigue ofreciendo las cinco recetas totales originales. Los desgloses siguientes están en el registro de descubrimiento.

## Matriz por dominio

| Dominio | Serie y unidad | Territorio y frecuencia | Desglose probado con observaciones | Decisión |
| --- | --- | --- | --- | --- |
| IPC | Variación anual, % | España y comunidades, mensual | Índice general en España y alimentos y bebidas no alcohólicas en cualquier comunidad autónoma | Mantener general y proponer el grupo de alimentos. [79181](https://www.ine.es/jaxiT3/Tabla.htm?t=79181) · [79182](https://www.ine.es/jaxiT3/Tabla.htm?t=79182) |
| IPC | Variación mensual, % | España y comunidades, mensual | Índice general en España y Cataluña | Mantener como desglose mensual con desambiguación explícita («este mes» o «mensual» frente a «respecto al año pasado»). [79181](https://www.ine.es/jaxiT3/Tabla.htm?t=79181) · [79182](https://www.ine.es/jaxiT3/Tabla.htm?t=79182) |
| IPC | Variación anual, % | Provincia, anual | Índice general en cualquier provincia | Candidata provincial con frecuencia propia, generalizada a las 50 provincias. [76154](https://www.ine.es/jaxiT3/Tabla.htm?t=76154) |
| EPA | Tasa de paro, % | España, anual | Ambos sexos, total de edad | Mantener como receta nacional. [72986](https://www.ine.es/jaxiT3/Tabla.htm?t=72986) |
| EPA | Tasa de paro, % | España y comunidades, anual | Menores de 25 años con tabla nacional-autonómica; extracción grabada en España y Andalucía. Mujeres de 20 a 24 años en Andalucía | El seguimiento territorial conserva tabla y definición; el MCP resuelve el valor territorial en cada ejecución. [72988](https://www.ine.es/jaxiT3/Tabla.htm?t=72988) |
| Población | Población residente, personas | España y comunidades, trimestral | Total nacional y mujeres de 25 años en la Comunidad de Madrid | Mantener total y proponer sexo y edad simple para combinaciones verificadas. [59583](https://www.ine.es/jaxiT3/Tabla.htm?t=59583) · [59238](https://www.ine.es/jaxiT3/Tabla.htm?t=59238) |
| Población | Población residente, personas | Provincia, trimestral | Total en cualquier provincia | Generalizada a las 50 provincias. [59589](https://www.ine.es/jaxiT3/Tabla.htm?t=59589) |
| Población | Población residente, personas | Municipio, anual a 1 de enero | Total en el municipio de Madrid | Aplazar. El catálogo consultado contiene 83 municipios y el contrato prueba Madrid. [79543](https://www.ine.es/jaxiT3/Tabla.htm?t=79543) |
| Vivienda | Variación anual del IPV, % | España y comunidades, trimestral | Vivienda nueva en España y vivienda de segunda mano en España y Madrid sobre la tabla de la receta general | Proponer vivienda nueva y segunda mano. [80270](https://www.ine.es/jaxiT3/Tabla.htm?t=80270) |
| Salarios | Ganancia media anual, euros corrientes | España y comunidades, anual | Media de mujeres en Galicia, de hombres en España y Galicia, y mediana en España y Galicia sobre la tabla de la receta total | Proponer sexo y mediana. [28191](https://www.ine.es/jaxiT3/Tabla.htm?t=28191) |
| Censo | Población según el censo, personas | España y comunidades, anual (2021–2026) | Total en España y Andalucía | Candidata. No mezclar con la Estadística Continua de Población (ECP). El desglose por sexo no tiene contrato. [67988](https://www.ine.es/jaxiT3/Tabla.htm?t=67988) |
| Viviendas del censo | Viviendas, recuento | España y comunidades, anual | Total en España y Andalucía; los seis tipos de vivienda en Andalucía | Candidata. Solo hay datos del censo de 2011. [3457](https://www.ine.es/jaxiT3/Tabla.htm?t=3457) |
| Indicadores urbanos | Población residente, personas | Ciudad, anual (2010–2025) | Total en Madrid, Barcelona, Sevilla y Valencia | Candidata. Ámbito NAC-MUN (113 ciudades); Ronda no figura entre ellas. Solo la población residente total tiene contrato. [69301](https://www.ine.es/jaxiT3/Tabla.htm?t=69301) |

## Límites confirmados

| Caso | Tratamiento |
| --- | --- |
| «Paro juvenil» en España frente a una comunidad | Mostrar la definición «Menores de 25 años». La tabla nacional 72986 devuelve franjas distintas y carece de esa etiqueta exacta. La 72988 devuelve esa categoría para ambos territorios. |
| «¿Y solo mujeres?» después de una comparación juvenil | El catálogo admite sexo y edad. El contrato de mujeres de 20 a 24 años en Andalucía verifica esa combinación concreta. El seguimiento con mujeres menores de 25 años en ambos territorios requerirá comprobar las observaciones de ese cruce. |
| Mes, trimestre o año | Declarar la periodicidad que confirman los datos. En el IPC y el IPV, «variación anual» nombra el horizonte de cálculo. La frecuencia de publicación es mensual y trimestral, respectivamente. El catálogo de 72988 contiene una referencia inicial T1, pero las observaciones de los tres contratos tienen periodo A y la tabla declara frecuencia anual. |
| Comparación de cambios de vivienda y salarios | Las tasas trimestrales interanuales del IPV y la ganancia media anual en euros tienen unidades y frecuencias distintas. Un crecimiento acumulado de vivienda exige verificar una serie de niveles del índice antes de calcularlo. |
| Provisionalidad y cobertura | Se observaron estados Avance en IPC nacional y Provisional en población. La tabla salarial 28191 contiene total nacional y 17 comunidades. Ceuta y Melilla no figuran en sus valores territoriales. |
| Provincia, municipio o comunidad con el mismo nombre | Pedir nivel territorial explícito: el modo provincial exige la palabra «provincia» en la pregunta. Se probaron todas las provincias en IPC y población; la cobertura municipal general queda pendiente. |
| Cobertura histórica y cambios de serie | El año inicial del catálogo se conserva en las grabaciones. El extremo observado en una muestra reciente solo acredita esa muestra. La continuidad histórica, cambios de base y comparabilidad a través de cambios de serie requieren una comprobación para cada ventana solicitada. La API no publica el año base de la serie; la tarjeta de fuente muestra el estado (Definitivo/Provisional/Avance) y la última modificación de la tabla. |
| Predicciones y territorios sin cobertura | El enrutador del MVP aplica guardas deterministas y rechaza los casos de regresión. Las expresiones territoriales ambiguas requieren aclaración. |

## Evidencia y reproducción

El registro de aplicación versionado contiene tablas, etiquetas exactas, unidad, frecuencia, nivel, sinónimos, territorios probados y controles de compatibilidad. La grabación de evaluación conserva las cinco llamadas con parámetros y respuestas, la fecha, los pares `FK_Variable:Id`, la URL y las observaciones por caso. Los identificadores de extracción se construyen exclusivamente con los valores devueltos en la cuarta llamada; no se guardan ni se inventan en el plan. [Registro](../app/capabilities.json) · [Grabación oficial](../evals/capabilities-evidence.json.gz)

Los **48 casos** devolvieron una serie cada uno (28 de la base post-Fase 1 y 20 nuevos de la Fase 5, incluidos 7 de capacidades base sin caso previo), con **1–11 observaciones** de los últimos seis periodos solicitados, salvo las capacidades de un solo periodo (viviendas del censo, solo 2011) y los ejemplos de un solo año. El recorrido completo tardó entre **3,2 y 35,5 segundos** en la ejecución de la base, con los mayores tiempos en consultas EPA. La muestra EPA llega a 2025 y la de salarios a 2024. Las demás fechas y estados precisos están en la grabación. Estos tiempos describen la ejecución observada, con tres consultas concurrentes.

```sh
python -m pytest -q
python -m evals.discover
python -m evals.live
```

`pytest` usa grabaciones. `evals.discover` repite las solicitudes con el MCP instalado, requiere salida de red al INE y reemplaza la grabación si todos los recorridos terminan. `evals.live` comprueba la API de consulta del MVP mediante una ejecución independiente.
