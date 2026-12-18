# España en datos V2 · Capacidades verificadas

Fases 0 y 1, con consultas al MCP oficial el 10 de diciembre de 2026 (Fase 0) y el 15 de diciembre de 2026 (Fase 1), y Fase 3a (PIB e IPCA), con consultas el 15 de diciembre de 2026, y Fase 5 (censos, viviendas del censo e indicadores urbanos), con consultas el 15 de diciembre de 2026. **Candidata** significa que el MCP devolvió observaciones con esos filtros y que la capacidad puede pasar al diseño del planificador. La aplicación ofrece diez recetas totales. Los desgloses siguientes están en el registro de descubrimiento.

## Matriz por dominio

| Dominio | Serie y unidad | Territorio y frecuencia | Desglose probado con observaciones | Decisión |
| --- | --- | --- | --- | --- |
| IPC | Variación anual, % | España y comunidades, mensual | Índice general en España y alimentos y bebidas no alcohólicas en España, en cualquier comunidad autónoma y en cualquier provincia | Mantener general y proponer el grupo de alimentos. [79181](https://www.ine.es/jaxiT3/Tabla.htm?t=79181) · [79182](https://www.ine.es/jaxiT3/Tabla.htm?t=79182) · [76154](https://www.ine.es/jaxiT3/Tabla.htm?t=76154) |
| IPC | Variación mensual, % | España y comunidades, mensual | Índice general en España y Cataluña | Mantener como desglose mensual con desambiguación explícita («este mes» o «mensual» frente a «respecto al año pasado»). [79181](https://www.ine.es/jaxiT3/Tabla.htm?t=79181) · [79182](https://www.ine.es/jaxiT3/Tabla.htm?t=79182) |
| IPC | Variación anual, % | Provincia, anual | Índice general en cualquier provincia | Candidata provincial con frecuencia propia, generalizada a las 50 provincias. [76154](https://www.ine.es/jaxiT3/Tabla.htm?t=76154) |
| EPA | Tasa de paro, % | España, anual | Ambos sexos, total de edad | Mantener como receta nacional. [72986](https://www.ine.es/jaxiT3/Tabla.htm?t=72986) |
| EPA | Tasa de paro, % | España y comunidades, anual | Menores de 25 años con tabla nacional-autonómica; extracción grabada en España y Andalucía. Mujeres de 20 a 24 años en Andalucía | El seguimiento territorial conserva tabla y definición; el MCP resuelve el valor territorial en cada ejecución. [72988](https://www.ine.es/jaxiT3/Tabla.htm?t=72988) |
| Población | Población residente, personas | España y comunidades, trimestral | Total nacional y mujeres de 25 años en la Comunidad de Madrid | Mantener total y proponer sexo y edad simple para combinaciones verificadas. [59583](https://www.ine.es/jaxiT3/Tabla.htm?t=59583) · [59238](https://www.ine.es/jaxiT3/Tabla.htm?t=59238) |
| Población | Población residente, personas | Provincia, trimestral | Total en cualquier provincia | Generalizada a las 50 provincias. [59589](https://www.ine.es/jaxiT3/Tabla.htm?t=59589) |
| Población | Población residente, personas | Municipio, anual a 1 de enero | Total en diez municipios verificados (Ronda, Madrid, Marbella, Sevilla, Málaga, Barcelona, Zaragoza, Vitoria-Gasteiz, Arriate y Murcia) | Candidata municipal (Fase 2). La tabla 79543 de ECP (83 municipios) queda sustituida por el padrón completo DPOP. [29005](https://www.ine.es/jaxiT3/Tabla.htm?t=29005) |
| Vivienda | Variación anual del IPV, % | España y comunidades, trimestral | Vivienda nueva en España y vivienda de segunda mano en España y en cualquier comunidad sobre la tabla de la receta general | Proponer vivienda nueva y segunda mano. [80270](https://www.ine.es/jaxiT3/Tabla.htm?t=80270) |
| Salarios | Ganancia media anual, euros corrientes | España y comunidades, anual | Media de mujeres en Galicia, de hombres en España y en cualquier comunidad, y mediana en España y en cualquier comunidad sobre la tabla de la receta total | Proponer sexo y mediana. [28191](https://www.ine.es/jaxiT3/Tabla.htm?t=28191) |
| PIB | Crecimiento intertrimestral e interanual, % (volumen encadenado, revisión 2024) | España, trimestral | Variación trimestral (0,6347 % en T3 2026) y variación anual (2,6632 % en T3 2026), serie ajustada de estacionalidad y calendario | Mantener ambas tasas como recetas nacionales. Son tasas, no niveles en euros; la variación anual es interanual por trimestre, no el crecimiento anual. [67822](https://www.ine.es/jaxiT3/Tabla.htm?t=67822) |
| PIB | PIB per cápita, euros corrientes | España y comunidades, anual | Dato base en España (34.237 € en 2025) y en Madrid (47.220 € en 2025) | Proponer per cápita nacional y autonómico. El PIB total por comunidad queda fuera: la tabla 80109 lo da en miles de euros (escala 1E3) y el motor solo admite escala 1E0. [80110](https://www.ine.es/jaxiT3/Tabla.htm?t=80110) |
| IPCA | Variación anual, % | España, mensual | Índice general (4,1 % en noviembre de 2026) | Mantener como receta nacional. El IPCA del INE no tiene desglose autonómico (las 42 tablas de la operación son nacionales) ni territorio eurozona: la comparación con la eurozona necesita Eurostat. [67256](https://www.ine.es/jaxiT3/Tabla.htm?t=67256) |
| Turismo hotelero | Viajeros y pernoctaciones en hoteles, mensual | España y comunidades, mensual | Viajeros en España y Andalucía; pernoctaciones en España y Madrid | Serie original sin desestacionalizar; la comparación válida es el mismo mes de años distintos. Solo hoteles. [2074](https://www.ine.es/jaxiT3/Tabla.htm?t=2074) |
| Llegadas de turistas | Turistas internacionales con pernoctación, personas, mensual | España y seis comunidades, mensual | Dato base en España y Madrid | Solo Andalucía, Balears (Illes), Canarias, Cataluña, Comunitat Valenciana y Madrid tienen desglose propio; no incluye excursionistas del mismo día. [10823](https://www.ine.es/jaxiT3/Tabla.htm?t=10823) |
| Ocupados (EPA) | Ocupados, personas, trimestral | España y comunidades, trimestral | Total, mujeres y hombres en España y Andalucía | Valores en miles de personas; se presentan en personas. No se suma entre trimestres. [65302](https://www.ine.es/jaxiT3/Tabla.htm?t=65302) |
| Activos (EPA) | Activos, personas, trimestral | España y comunidades, trimestral | Total, mujeres y hombres en España y Andalucía | Valores en miles de personas; se presentan en personas. No se suma entre trimestres. [65293](https://www.ine.es/jaxiT3/Tabla.htm?t=65293) |
| EPA | Tasa de paro de mujeres y de hombres, %, anual | España y comunidades, anual | Mujeres y hombres, total de edad, en España y Andalucía | La comparación territorial usa periodos anuales comunes. [72988](https://www.ine.es/jaxiT3/Tabla.htm?t=72988) |
| Nacimientos | Nacimientos, anual | España y comunidades, anual | Total por lugar de residencia de la madre en España y Madrid | La última cifra puede ser provisional. [6507](https://www.ine.es/jaxiT3/Tabla.htm?t=6507) |
| Defunciones | Defunciones, personas, anual | Solo ámbito nacional, anual | Total nacional | Sin contrato regional: las tablas por CCAA devuelven la serie triplicada y las tablas por edad no tienen total. [58701](https://www.ine.es/jaxiT3/Tabla.htm?t=58701) |
| Esperanza de vida | Esperanza de vida al nacer, años, anual | España y comunidades, anual | Ambos sexos, 0 años, en España y Madrid | Serie anual larga y estable. [27153](https://www.ine.es/jaxiT3/Tabla.htm?t=27153) · [27154](https://www.ine.es/jaxiT3/Tabla.htm?t=27154) |
| Saldo vegetativo | Saldo vegetativo por mil habitantes, anual | España y comunidades, anual | Total nacional y Madrid | No es la cifra absoluta de personas: nacimientos menos defunciones por cada mil habitantes. La tabla 77122 duplica a la 1450 con los mismos datos. [1416](https://www.ine.es/jaxiT3/Tabla.htm?t=1416) · [1450](https://www.ine.es/jaxiT3/Tabla.htm?t=1450) |

## Fase 3b (turismo, EPA completa y demografía vital)

Con consultas al MCP oficial el 15 de diciembre de 2026. El registro pasa a la versión 3 con **66 capacidades** (37 anteriores + 29 nuevas), **17 dominios**, **16 operaciones** y **27 tablas**, y la grabación a **83 casos** (54 anteriores + 29 nuevos de esta fase). Los 42 casos de esta fase devolvieron una serie cada uno con 1–6 observaciones. La EPA completa añade ocupados y activos (total, mujeres y hombres) y la tasa de paro por sexo; la demografía vital añade nacimientos, defunciones (solo nacional), esperanza de vida y saldo vegetativo por mil habitantes.

Límites confirmados en esta fase: la ocupación hotelera (grado de ocupación, %) no es viajeros ni pernoctaciones y queda fuera; las defunciones no bajan a comunidad; las llegadas de turistas solo tienen desglose propio en seis comunidades; el crecimiento vegetativo absoluto (nacimientos menos defunciones en personas) no tiene tabla directa y se cubre como saldo por mil habitantes (IDB); los cruces de edad en ocupados y activos y de sexo en nacimientos, defunciones y esperanza de vida no están verificados y se rechazan.
| Población proyectada | Población residente proyectada, personas | España y comunidades, anual | Total en España y en Madrid y Andalucía, años 2040 y 2050 | Proyección oficial del INE (2026–2076), no un dato observado: la respuesta va siempre etiquetada como proyección. [36643](https://www.ine.es/jaxiT3/Tabla.htm?t=36643) · [36680](https://www.ine.es/jaxiT3/Tabla.htm?t=36680) |
| Hogares proyectados | Hogares proyectados, hogares | España y comunidades, anual | Total en España y en Madrid, año 2040 | Proyección oficial del INE (2026–2041), no un dato observado: la respuesta va siempre etiquetada como proyección. [54562](https://www.ine.es/jaxiT3/Tabla.htm?t=54562) |

## Fase 4: series largas, rangos libres y proyecciones

El registro pasa de 71 a **75 capacidades** (21 dominios, 21 operaciones, 33 tablas) y la
grabación de evidencia de 83 a **90 casos**. Detalle en
[docs/fase-4.md](fase-4.md): rangos libres con meses (`date_range`),
«últimos N meses/años», topes de ventana por dominio con aviso de cambio de
base, verificador de rankings y multi-indicador, gráficos y CSV en Telegram,
y las proyecciones oficiales PROP/PROH como única excepción a la guarda de
años futuros.
| Censo | Población según el censo, personas | España y comunidades, anual (2021–2026) | Total en España y Andalucía | Candidata. No mezclar con la Estadística Continua de Población (ECP). El desglose por sexo no tiene contrato. [67988](https://www.ine.es/jaxiT3/Tabla.htm?t=67988) |
| Viviendas del censo | Viviendas, recuento | España y comunidades, anual | Total en España y Andalucía; los seis tipos de vivienda en Andalucía | Candidata. Solo hay datos del censo de 2011. [3457](https://www.ine.es/jaxiT3/Tabla.htm?t=3457) |
| Indicadores urbanos | Población residente, personas | Ciudad, anual (2010–2025) | Total en Madrid, Barcelona, Sevilla y Valencia | Candidata. Ámbito NAC-MUN (113 ciudades); Ronda no figura entre ellas. Solo la población residente total tiene contrato. [69301](https://www.ine.es/jaxiT3/Tabla.htm?t=69301) |

## Fase 5: censos, viviendas del censo e indicadores urbanos

El registro pasa de 75 a **86 capacidades** (24 dominios, 24 operaciones, 36 tablas) y la
grabación de evidencia de 90 a **110 casos**. Detalle en
[docs/fase-5.md](fase-5.md): población según el censo (CENSOP), viviendas del
censo de 2011 (CENSOPV) con seis tipos de vivienda, y población residente en
cuatro ciudades verificadas de Indicadores Urbanos (UA).

## El LLM discrimina: España por defecto, pregunta y memoria

El registro pasa de 86 a **88 capacidades** (versión 6) y la grabación de
evidencia de 110 a **112 casos**: se añaden `ipc.food.national` (IPC de
alimentos en España, tabla 79181) e `ipc.food.province` (IPC de alimentos
en cualquier provincia, tabla 76154), verificadas en vivo con el MCP
oficial el 18 de diciembre de 2026. Sin ellas, «¿Cuánto ha subido la
cesta de la compra en 2024?» sin territorio no se podía responder: el
plan del LLM (IPC de alimentos + España) se rechazaba por no existir la
combinación en el registro.

Los cuatro principios aprobados el 18 de diciembre de 2026:

1. **Sin territorio, España.** La pregunta sin territorio se responde
   con la media nacional y la respuesta lo dice siempre («Dato de
   España» en la primera línea y aviso explícito). Un territorio
   mencionado nunca se sustituye por España.
2. **Dato que no existe para ese territorio.** Se indica y se propone
   lo más cercano que sí existe, preguntando cuál quiere («IPC de
   alimentos no se publica por municipio. ¿Te vale la provincia de
   Málaga, Andalucía o España?»). Nunca se responde con otro territorio
   sin avisar.
3. **Memoria conversacional.** El último plan válido o pendiente se
   guarda en memoria del proceso por chat en Telegram (nada en disco)
   y se borra con `/start` o con una pregunta nueva sin relación. Un
   seguimiento («Madrid», «¿Y en 2023?») continúa la pregunta anterior
   sin repetirla; una pregunta nueva no hereda el territorio anterior.
4. **El LLM interpreta, el código valida.** El LLM decide indicador,
   territorio, periodo y si la pregunta es ambigua; el código solo
   comprueba que la combinación está verificada en el registro. El LLM
   nunca aporta cifras ni redacta la respuesta final, y la guarda de
   causalidad sigue intacta: no se puede rodear por el planificador.

Límite conocido: el seguimiento «¿y el mes pasado?» no desplaza el
periodo por el enrutador determinista (conserva el periodo anterior);
la vía LLM puede intentarlo con la fecha actual ya en el prompt, sin
test que lo cubra.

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
| Eurozona e IPCA autonómico | La operación IPCA (18) solo publica índices nacionales; no hay tabla autonómica ni territorio eurozona en el INE. «IPCA de Madrid» y «frente a la eurozona» se rechazan con un límite explícito. |
| Crecimiento anual del PIB por comunidad | La tabla 80111 (CRE, tasas de variación interanuales de volumen, 2001–2025) se verificó en vivo, pero tiene una sola dimensión (territorio) y el registro exige filtros no vacíos en las capacidades públicas; queda pendiente una extensión del registro para tablas de una sola dimensión. El crecimiento del PIB por comunidad tampoco se sustituye por la serie trimestral nacional. |
| PIB total por comunidad | La tabla 80109 da el PIB en miles de euros (escala 1E3) y el motor de observaciones solo admite escala 1E0; añadirlo exige tratar la escala antes de calcular. |

## Evidencia y reproducción

El registro de aplicación versionado contiene tablas, etiquetas exactas, unidad, frecuencia, nivel, sinónimos, territorios probados y controles de compatibilidad. La grabación de evaluación conserva las cinco llamadas con parámetros y respuestas, la fecha, los pares `FK_Variable:Id`, la URL y las observaciones por caso. Los identificadores de extracción se construyen exclusivamente con los valores devueltos en la cuarta llamada; no se guardan ni se inventan en el plan. [Registro](../app/capabilities.json) · [Grabación oficial](../evals/capabilities-evidence.json.gz)

Los **110 casos** devolvieron una serie cada uno (90 del main con las Fases 1–4 y 20 nuevos de la Fase 5: 7 de cobertura de capacidades base sin caso y 13 de los dominios nuevos —censos, viviendas del censo e indicadores urbanos—), con **1–11 observaciones** de los últimos seis periodos solicitados, salvo las capacidades de un solo periodo (viviendas del censo, solo 2011) y los ejemplos de un solo año. El recorrido completo tardó entre **3,2 y 35,5 segundos** en la ejecución de la base, con los mayores tiempos en consultas EPA. La muestra EPA llega a 2025 y la de salarios a 2024. La muestra de PIB trimestral llega a T3 2026, la de IPCA a noviembre de 2026 y la de PIB per cápita a 2025. Las demás fechas y estados precisos están en la grabación. Estos tiempos describen la ejecución observada, con tres consultas concurrentes.

```sh
python -m pytest -q
python -m evals.discover
python -m evals.live
```

`pytest` usa grabaciones. `evals.discover` repite las solicitudes con el MCP instalado, requiere salida de red al INE y reemplaza la grabación si todos los recorridos terminan. `evals.live` comprueba la API de consulta del MVP mediante una ejecución independiente.

Para probar un solo caso sin re-grabar toda la evidencia:

```sh
python -m evals.discover --list-cases
python -m evals.discover --case 1
python -m evals.discover --case ipc-79181-España
```

`--case` acepta la posición, el id `<dominio>-<tabla>-<territorio>` o la tabla cuando es única; si el id o la tabla corresponden a varios casos, pide la posición. La evidencia del caso se muestra en JSON por stdout y no toca la grabación completa. Con tablas como argumento posicional (`python -m evals.discover 29005`) se re-graban solo esas tablas y el resultado se mezcla con la grabación anterior.
