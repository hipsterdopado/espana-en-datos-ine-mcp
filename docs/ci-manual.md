# Añadir la CI a mano (bloqueo 403 de la GitHub App)

## Qué está bloqueado

La GitHub App de Muse puede crear ramas en
`hipsterdopado/espana-en-datos-ine-mcp`, pero **no puede escribir
contenido**: tanto `push_files` (Git Data API, `POST /git/trees`) como
la creación de un archivo (Contents API,
`PUT /contents/.github/workflows/ci.yml`) devuelven

```text
403 Resource not accessible by integration
```

Es el mismo 403 que dejó pendiente el workflow de CI desde el PR #2.
En un push anterior por instantánea sí funcionó (p. ej. el commit
`b4f52f04` en `feat/workers-ai-planner`), así que el bloqueo parece un
cambio en los permisos de la instalación de la App, no una limitación
permanente del método. Conviene revisar en GitHub: Settings →
Applications → Muse → permisos de la instalación (Contents: escritura)
y reinstalar o ampliar el acceso al repositorio si hace falta.

Reintento el 2026-12-16: `github push-files` sobre la rama remota
`chore/ci-y-discover` (que ya existe en `aea2bd3`, solo con `tests.yml`)
volvió a fallar con el mismo 403 en `POST /git/trees`
(`Resource not accessible by integration`). El parche de la Opción A
sigue siendo la vía; se verificó que se aplica limpio sobre un clon
virgen de `main` en `aea2bd3`.

## Contenido de esta rama

Rama `chore/ci-y-discover`, desde `main` en `aea2bd3`. Cambios:

| Archivo | Cambio |
| --- | --- |
| `.github/workflows/ci.yml` | Workflow nuevo: ejecuta `pytest -q` con Python 3.12 en push/PR |
| `evals/discover.py` | `--case` (posición, id o tabla única) y `--list-cases` |
| `tests/test_discover.py` | 15 tests nuevos del modo de caso suelto |
| `docs/capacidades-v2.md` | Documenta `--case` y `--list-cases` |
| `docs/ci-manual.md` | Este documento |

Suite local en verde: **388 passed** (373 base + 15 nuevos).

Nota: `ci.yml` duplica el trabajo de `.github/workflows/tests.yml`,
que ya ejecuta la suite en push/PR. Si se acepta `ci.yml`, valorar
eliminar `tests.yml` en un PR posterior para no correr la suite dos
veces; si no, basta con no subir `ci.yml`.

## Opción A — aplicar el parche desde un equipo con acceso de escritura

El parche con los 5 archivos está en
`plan-completo/fase-0.patch` (junto a este clon). Desde un clon con
permiso de escritura:

```sh
git clone https://github.com/hipsterdopado/espana-en-datos-ine-mcp.git
cd espana-en-datos-ine-mcp
git fetch origin
git checkout -b chore/ci-y-discover origin/main
git apply /ruta/a/fase-0.patch
git add -A && git commit -m "chore: CI workflow y modo de caso suelto en discover"
git push -u origin chore/ci-y-discover
```

La rama remota `chore/ci-y-discover` ya existe en `aea2bd3` (solo con
`tests.yml`), así que el push anterior es un avance rápido (fast-forward)
y no hace falta forzar nada; si el clon ya tiene la rama, basta con
`git checkout chore/ci-y-discover` tras el fetch en vez del
`checkout -b`.

Después, abrir el PR contra `main` con este cuerpo:

```text
## Qué cambia

- `.github/workflows/ci.yml`: ejecuta la suite (`pytest -q`, Python 3.12)
  en push y PR.
- `evals/discover.py`: `--case <id>` prueba un solo caso de
  descubrimiento (posición 1-13, id `<dominio>-<tabla>-<territorio>` o
  tabla cuando es única) y muestra su evidencia en JSON por stdout sin
  re-grabar `evals/capabilities-evidence.json.gz`; `--list-cases`
  lista los 13 casos.
- `tests/test_discover.py`: 15 tests (resolución de casos, ambos modos).
- `docs/capacidades-v2.md` y `docs/ci-manual.md`: documentación.

## Verificación

Suite completa en verde: 388 passed (373 base + 15 nuevos).

## Bloqueo conocido

La GitHub App no pudo subir la rama (403 `Resource not accessible by
integration` en la Git Data API y en la Contents API); la rama se subió
a mano. Ver `docs/ci-manual.md`.
```

## Opción B — solo el workflow, desde la web de GitHub

Si solo hace falta `ci.yml`, sin clonar nada:

1. En GitHub, abrir el repositorio y la rama `main`.
2. Add file → Create new file.
3. Nombre: `.github/workflows/ci.yml`.
4. Pegar este contenido:

```yaml
name: CI

on:
  push:
  pull_request:

permissions:
  contents: read

jobs:
  pytest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: requirements-dev.txt
      - name: Install dependencies
        run: python -m pip install -r requirements-dev.txt
      - name: Run reproducible tests
        run: python -m pytest -q
```

5. Commit new file directamente en `main` o en una rama nueva y abrir
   el PR.
