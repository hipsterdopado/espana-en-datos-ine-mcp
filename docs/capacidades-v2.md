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
| Población | Población residente, personas | Municipio, anual a 1 de enero | Total en diez municipios verificados (Ronda, Madrid, Marbella, Sevilla, Málaga, Barcelona, Zaragoza, Vitoria-Gasteiz, Arriate y Murcia) | Candidata municipal (Fase 2). La tabla 79543 de ECP (83 municipios) queda sustituida por el padrón completo DPOP. [29005](https://www.ine.es/jaxiT3/Tabla.htm?t=29005) |
| Vivienda | Variación anual del IPV, % | España y comunidades, trimestral | Vivienda nueva en España y vivienda de segunda mano en España y en cualquier comunidad sobre la tabla de la receta general | Proponer vivienda nueva y segunda mano. [80270](https://www.ine.es/jaxiT3/Tabla.htm?t=80270) |
| Salarios | Ganancia media anual, euros corrientes | España y comunidades, anual | Media de mujeres en Galicia, de hombres en España y en cualquier comunidad, y mediana en España y en cualquier comunidad sobre la tabla de la receta total | Proponer sexo y mediana. [28191](https://www.ine.es/jaxiT3/Tabla.htm?t=28191) |
| Población proyectada | Población residente proyectada, personas | España y comunidades, anual | Total en España y en Madrid y Andalucía, años 2040 y 2050 | Proyección oficial del INE (2026–2076), no un dato observado: la respuesta va siempre etiquetada como proyección. [36643](https://www.ine.es/jaxiT3/Tabla.htm?t=36643) · [36680](https://www.ine.es/jaxiT3/Tabla.htm?t=36680) |
| Hogares proyectados | Hogares proyectados, hogares | España y comunidades, anual | Total en España y en Madrid, año 2040 | Proyección oficial del INE (2026–2041), no un dato observado: la respuesta va siempre etiquetada como proyección. [54562](https://www.ine.es/jaxiT3/Tabla.htm?t=54562) |

## Fase 4: series largas, rangos libres y proyecciones

El registro pasa de 37 a **41 capacidades** (11 dominios, 20 tablas) y la
grabación de evidencia de 49 a **56 casos**. Detalle en
[docs/fase-4.md](fase-4.md): rangos libres con meses (`date_range`),
«últimos N meses/años», topes de ventana por dominio con aviso de cambio de
base, verificador de rankings y multi-indicador, gráficos y CSV en Telegram,
y las proyecciones oficiales PROP/PROH como única excepción a la guarda de
años futuros.

## Límites confirmados

| Caso | Tratamiento |
| --- | --- |
| Series largas y cambios de base | Cada dominio tiene una ventana máxima en el registro (`windows` en `capabilities.json`: 15 años para el IPC, 25 para paro, población, vivienda y salarios). Si la ventana cruza un cambio de base o de metodología (IPC 2002–2022, EPA 2005 y 2021, IPV 2015), la respuesta lo advierte. |
| Proyecciones oficiales | La única excepción a la guarda de años futuros: PROP cubre 2026–2076 y PROH 2026–2041, verificados en vivo. Fuera de ese horizonte, sin año, o para otros indicadores, la proyección se rechaza. Toda respuesta va etiquetada como proyección oficial, nunca como dato observado. |
| Rankings | El verificador compara territorios en el último periodo común, pero la consulta sigue limitada a cuatro territorios: un ranking con un solo territorio no es verificable y se dice así. |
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

Los **28 casos** devolvieron una serie cada uno, con **1–11 observaciones** de los últimos seis periodos solicitados. El recorrido completo tardó entre **3,2 y 35,5 segundos** en esta ejecución, con los mayores tiempos en consultas EPA. La muestra EPA llega a 2025 y la de salarios a 2024. Las demás fechas y estados precisos están en la grabación. Estos tiempos describen la ejecución observada, con tres consultas concurrentes.

```sh
python -m pytest -q
python -m evals.discover
python -m evals.live
```

`pytest` usa grabaciones. `evals.discover` repite las solicitudes con el MCP instalado, requiere salida de red al INE y reemplaza la grabación si todos los recorridos terminan. `evals.live` comprueba la API de consulta del MVP mediante una ejecución independiente.
