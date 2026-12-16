# Explorador del catálogo del INE

El explorador lista lo que el MCP oficial publica, en vivo y sin pasar
por el registro de capacidades verificadas. Sirve para descubrir qué
existe (operaciones, tablas, variables, valores) antes de decidir si
una capacidad merece el camino habitual de verificación. No sirve para
afirmar cifras.

## Advertencia

Toda respuesta del explorador lleva `"verified": false` y esta
advertencia:

> Explorador del catálogo: datos sin verificar. Sirven para descubrir
> qué publica el INE, no para afirmar cifras: ningún resultado de aquí
> pasa por el registro de capacidades ni por el verificador.

La vista previa de datos (`POST .../data`) no comprueba unidad,
frecuencia, periodo ni procedencia. No alimenta respuestas, cálculos,
comparaciones ni el verificador de afirmaciones.

## Endpoints

| Endpoint | Parámetros | Devuelve |
| --- | --- | --- |
| `GET /api/explorer/operations` | `q` (opcional, término de búsqueda) | Operaciones: id, código, nombre |
| `GET /api/explorer/operations/{operation_id}/tables` | `q`, `top_n` (máx. 500) | Tablas: id, nombre, código, frecuencia |
| `GET /api/explorer/tables/{table_id}/groups` | `operation_id` | Variables: id, nombre |
| `GET /api/explorer/tables/{table_id}/values` | `operation_id`, `group_id`, `q`, `top_n` (máx. 300) | Valores: id, nombre, variable |
| `POST /api/explorer/tables/{table_id}/data` | JSON `{operation_id, tv, nult}` (máx. 5 selecciones, 6 periodos) | Series sin validar, con URL oficial |

Los identificadores deben ser numéricos y los filtros `tv` tienen
forma `variable:valor` (p. ej. `["19:2813"]`). El mismo límite por IP y
minuto que `/api/query` se aplica a estos endpoints.

## Ejemplo

```sh
# Operaciones que mencionan lo urbano
curl 'http://localhost:3000/api/explorer/operations?q=urbano'
# Tablas de Indicadores Urbanos (operación 10)
curl 'http://localhost:3000/api/explorer/operations/10/tables'
# Variables de la tabla Demografía (69301)
curl 'http://localhost:3000/api/explorer/tables/69301/groups?operation_id=10'
# Ciudades de esa tabla
curl 'http://localhost:3000/api/explorer/tables/69301/values?operation_id=10&group_id=144230'
```

## Cómo se descubrió cada capacidad nueva

Las tres capacidades de la Fase 5 se encontraron con el explorador y
luego se verificaron con casos de descubrimiento:

- **UA 69301 «Demografía»**: sin términos, el paso 2 devuelve 0
  tablas; con `indicadores urbanos` devuelve 42 (7 temas × 6 ámbitos).
  La tabla elegida es la de ámbito `NAC-MUN`, con 113 ciudades.
- **CENSOPV 3457**: 2 dimensiones (territorio y tipo de vivienda) y
  un único periodo publicado, 2011.
- **CENSOP 67988**: 2 dimensiones (territorio y sexo), anual 2021–2026.
