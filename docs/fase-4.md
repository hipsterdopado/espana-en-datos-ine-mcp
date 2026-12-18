# Fase 4 — Mecánicas avanzadas

Fecha: 16 de diciembre de 2026. Rama `feat/fase-4-series-largas`, base `aea2bd3`.
Registro de capacidades v2: **24 capacidades** (20 + 4 nuevas), 7 dominios,
13 tablas. Evidencia en `evals/capabilities-evidence.json.gz` (20 casos:
13 anteriores + 7 nuevos de esta fase).

## 1. Series largas y rangos libres

El plan admite ahora un rango libre de fechas (`PeriodSelection.date_range`,
ISO `AAAA-MM-DD`) además de años y recuento de periodos:

| Pregunta | Periodo resuelto |
|---|---|
| `IPC de España entre marzo y junio de 2024` | `2024-03-01` a `2024-06-30` (4 observaciones mensuales) |
| `IPC de España en noviembre de 2026` | `2026-11-01` a `2026-11-30` |
| `IPC de España desde marzo de 2020` | abierto hasta el mes actual |
| `Inflación de España en los últimos 12 meses` | `count=12` (12 periodos mensuales) |
| `Tasa de paro de España en los últimos 5 años` | `count=5` (5 periodos anuales) |
| `Tasa de paro de España desde 2010` | años 2010–2026 (16 observaciones; 2026 aún sin publicar) |

El MCP recibe el rango como `date` (`AAAAMMDD:AAAAMMDD`); sin rango, el
comportamiento anterior (`nult` o rangos anuales) no cambia. `ine.py`
comprueba que el INE devuelve todos los periodos del rango según la
frecuencia; en rangos abiertos se exige solo hasta el último dato publicado.

### Topes de ventana y cambios de base

Cada dominio tiene su tope en el registro (`capabilities.json`, `windows`):

| Dominio | Ventana máxima | Cambios de base/metodología |
|---|---|---|
| ipc | 15 años | 2002, 2007, 2012, 2017, 2022 |
| epa | 25 años | 2005, 2021 |
| population | 25 años | — |
| housing | 25 años | 2015 |
| wages | 25 años | — |
| projection | 50 años | — |
| households | 15 años | — |

Si la ventana cruza un cambio de base, la respuesta lo advierte
(`main.base_change_warning`): el INE enlaza la serie, pero la metodología
puede haber cambiado. Los rangos con meses solo están verificados para el
IPC mensual; para el resto de dominios se rechazan con un mensaje claro.

Evidencia grabada en vivo: IPC 2016–2026 (131 observaciones mensuales) y
IPC marzo–junio de 2024 (4 observaciones).

## 2. Verificador multi-indicador y de rankings

`app/verifier.py` cubre ahora tres formas de afirmación sin cifras sueltas:

- **Ranking**: «Andalucía tiene la tasa de paro más alta» — se compara el
  último periodo común de la tabla. Correcta si ese territorio es el extremo.
- **Comparación territorial**: «Madrid tiene menos paro que Cataluña» — se
  comparan los dos territorios en el último periodo común.
- **Multi-indicador** (`verify_multi_indicator`, `POST /api/verify`): una
  afirmación con cifras de dos o más indicadores («La inflación fue del
  3,2 % en 2024 y el paro del 11,3 %») ejecuta una consulta por indicador,
  cada una con su propio contrato, y verifica cada cifra contra su resultado.
  El veredicto es correcta solo si todas coinciden; incorrecta si alguna se
  aleja más del doble de la tolerancia; imprecisa en el resto.

Las tolerancias no cambian (0,05 absoluto o 0,5 % relativo). Las
predicciones no oficiales y las combinaciones sin contrato se siguen
rechazando igual que antes. Las preguntas por causas («¿por qué subió el
IPC?») también se rechazan, con la guarda de causalidad de
`app/recipes.py`: el INE publica las cifras, no sus causas, así que
devolver el valor como respuesta al porqué sería engañoso. (Esta frase
decía antes que la causalidad «se seguía rechazando», cuando en realidad
la pregunta se resolvía y devolvía la cifra pelada; la guarda lo corrige.)

## 3. Gráficos y CSV en Telegram

El bot envía, tras el texto de la respuesta, el gráfico y el CSV cuando la
consulta devuelve datos (`app/chart.py`, `app/telegram.py`):

- **Foto**: el mismo gráfico de la web (líneas si hay serie, barras si es
  un solo periodo por territorio), renderizado en el servidor con
  matplotlib (backend Agg). Si la proyección es oficial, el título lo dice.
  Sin matplotlib instalado, el bot sigue respondiendo solo con texto.
- **Documento**: `espana-en-datos.csv`, con las mismas columnas y formato
  que la exportación de la web (`Territorio,Periodo,Valor,Unidad,Estado`,
  campos entre comillas, CRLF, BOM).

Si la consulta falla, solo llega el texto del error: no se envían adjuntos.

## 4. Proyecciones oficiales (PROP/PROH)

Las proyecciones del INE son la **única** excepción a la guarda de años
futuros, y solo con la etiqueta explícita de proyección oficial. Capacidades
nuevas (evidencia grabada en vivo):

| Capacidad | Operación | Tabla | Nivel | Decisión |
|---|---|---|---|---|
| `projection.total.national` | PROP (326) | 36643 | nacional | baseline |
| `projection.total.regional` | PROP (326) | 36680 | regional | candidate |
| `households.total.national` | PROH (70) | 54562 | nacional | baseline |
| `households.total.regional` | PROH (70) | 54562 | regional | candidate |

Horizontes verificados en vivo: PROP cubre **2026–2076** (la tabla empieza
en 2026, año base, y el último año con datos es 2076) y PROH **2026–2041**.
Preguntas fuera del horizonte, sin año, o de proyección para otros
indicadores (IPC, paro, vivienda, salarios) se rechazan.

Toda respuesta de proyección lleva la etiqueta en tres sitios: la
interpretación («Proyección oficial del INE (no un dato observado)»), la
nota de compatibilidad del registro (que se muestra como aviso) y el título
del gráfico en Telegram. El enrutador solo trata como proyección una
pregunta que diga «proyección» o que mencione un año futuro junto a
población o hogares; «¿Cuánto subirá el IPC en 2027?» sigue rechazándose.

Valores verificados en vivo:

| Pregunta | Respuesta real |
|---|---|
| ¿Cuántos habitantes tendrá España en 2050 según la proyección del INE? | 54 558 627,78 personas (2050-01-01) |
| Proyección de población de Madrid en 2040 | 8 165 904,73 personas (2040-01-01) |
| ¿Cuántos hogares habrá en España en 2040 según la proyección del INE? | 21 867 217 hogares (2040-01-01) |

Detalle técnico: la dimensión geográfica de PROH mezcla CCAA y provincias
en una sola variable; `aliases_for` da prioridad al alias autonómico para
esas dimensiones (`app/ine.py`).

## 5. Qué queda como diseño (no implementado en esta fase)

- **Ranking de las 17 CCAA de una vez** (mecánica A, Fase 1): el plan sigue
  limitado a 4 territorios. El verificador de rankings ya funciona con los
  territorios de la consulta, pero no hay consulta de 17 CCAA.
- **Alertas de indicadores** (mecánica J, Fase 5): requiere persistencia y
  un scheduler; el proyecto no tiene ni base de datos ni cron.
- **Modo explorador del catálogo completo** (mecánica I, Fase 5): listar
  operaciones y tablas del MCP en vivo sin pasar por el registro curado
  rompería la garantía de verificación; queda fuera.
- **Proyección provincial** (PROP tabla 36726, provincias): descubierta en
  el catálogo pero sin caso de descubrimiento ni capacidad; el nivel
  provincial de proyecciones queda pendiente de verificar.
- **Proyección por sexo o edad**: las tablas PROP tienen esas dimensiones,
  pero no hay contratos de extracción para ellas.

## 6. Ejecutar la evidencia en vivo

El entorno necesita el `NO_PROXY` saneado (las entradas IPv6 entre
corchetes rompen el parseo de URLs de httpx dentro del servidor MCP) y que
`servicios.ine.es` vaya por el proxy de salida:

```sh
INE_MCP_COMMAND="/tmp/ine-mcp-local" NO_PROXY="localhost,127.0.0.1,::1" \
  python -m evals.live
```

`python -m evals.discover <tabla>` re-graba solo los casos de esa tabla y
los fusiona con la evidencia existente.
