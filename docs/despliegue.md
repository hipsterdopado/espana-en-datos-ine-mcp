# Despliegue gratuito

Documentación de Render y Cloudflare consultada el 10 de diciembre de 2026. La configuración crea un servicio web Docker Free y usa Cloudflare Pages para los archivos estáticos. Puedes usar los subdominios de ambos proveedores.

## 1. Preparar el repositorio y Pages

1. Sube el proyecto a un repositorio propio.
2. En Cloudflare, abre **Workers & Pages → Create application → Pages → Direct Upload** y elige un nombre. Conserva el subdominio `https://<proyecto>.pages.dev`. Si Pages solicita un primer despliegue, sube `frontend/` con `API_BASE` vacío y verifica que se ven los ejemplos.
3. Revisa el contenido del directorio. La raíz de la publicación debe contener `index.html`, `config.js`, `examples.json` y `vendor/`. El límite Free es de 20.000 archivos y 25 MiB por archivo. [Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/) · [Límites de Pages](https://developers.cloudflare.com/pages/platform/limits/)

## 2. Crear el servicio Render Free

1. En Render, crea un **Blueprint**, conecta el repositorio y selecciona la rama de publicación. Render leerá `render.yaml` desde la raíz.
2. Comprueba que el servicio figura como **Free**, Docker, con `/health` como comprobación. Completa `CORS_ORIGINS` con `https://<proyecto>.pages.dev`, sin barra final. Conserva `LLM_PROVIDER=none`.
3. Confirma la creación cuando el resumen indique instancia Free y ningún recurso adicional. La guía oficial documenta 750 horas gratuitas por espacio de trabajo al mes. Render puede suspender servicios cuando se agotan las cuotas en espacios sin método de pago. Verifica los términos que muestre tu cuenta antes de confirmar. [Render Free](https://render.com/docs/free) · [Especificación de Blueprints](https://render.com/docs/blueprint-spec)
4. Copia el origen que Render muestra para el servicio, abre `https://<servicio>.onrender.com/health` y confirma `{"status":"ok","mcp":"ready"}`.

## 3. Conectar y comprobar

1. Escribe el origen de Render en `frontend/config.js` y vuelve a subir el contenido completo de `frontend/` a Pages. Ejemplo de valor: `export const API_BASE = "https://<servicio>.onrender.com";`.
2. Abre la URL de Pages, prueba los cinco ejemplos y pulsa **Consultar**. Revisa la respuesta, el enlace oficial y la traza en ese orden. Prueba CSV y PNG desde un navegador de escritorio.
3. Verifica CORS con una solicitud preflight al backend. El origen de Pages debe recibir su valor exacto en `Access-Control-Allow-Origin`. Un origen ajeno debe quedar sin ese encabezado.

   ```sh
   curl -i -X OPTIONS 'https://<servicio>.onrender.com/api/query' \
     -H 'Origin: https://<proyecto>.pages.dev' \
     -H 'Access-Control-Request-Method: POST' \
     -H 'Access-Control-Request-Headers: content-type'
   ```

4. Tras dejar el servicio 15 minutos sin peticiones, abre Pages en una sesión nueva. Comprueba que los ejemplos aparecen mientras se muestra «Despertando el servicio gratuito…». Espera la conexión y repite una consulta. El cronómetro de esta prueba pertenece al proveedor y varía según el arranque.
5. Comprueba el plan y el uso en los paneles de ambas cuentas. El despliegue consta de un proyecto Pages estático y un servicio Render Free sin disco. Mantén el LLM desactivado (`LLM_PROVIDER=none`) salvo que actives Workers AI según la sección siguiente. Evita vincular un método de pago a la demo. Si la cuenta exige facturación o un recurso de pago, deja pendiente la activación.

## 4. Activar Workers AI (opcional, requiere aprobación)

La demo funciona sin LLM. Para activar el planificador de consultas ambiguas
y frases cortas:

1. En Cloudflare, crea un token API **nuevo** con un único permiso:
   **Account → Workers AI → Read**, limitado a tu cuenta. No reutilices un token de
   Pages: no tiene permiso de Workers AI. (La guía REST de Cloudflare crea este token
   desde **Workers AI → Use REST API → Create a Workers AI API Token**.)
2. En Render, en el servicio `espana-en-datos`, añade las variables
   `CLOUDFLARE_ACCOUNT_ID` y `CLOUDFLARE_API_TOKEN` con los valores de tu cuenta, y
   cambia `LLM_PROVIDER` de `none` a `cloudflare`. `CLOUDFLARE_AI_MODEL`
   (`@cf/meta/llama-3.3-70b-instruct-fp8-fast` por defecto) y `LLM_TIMEOUT_SECONDS` (`6` por
   defecto) se controlan también solo desde el panel: en `render.yaml` van
   con `sync: false`, igual que `LLM_PROVIDER`. Sin esa marca, el Blueprint
   los resetearía a sus valores por defecto en cada despliegue y pisaría el
   modelo o el timeout puestos en el panel.
   No pongas el token en el repositorio ni en Pages: solo vive en Render.
   `LLM_PROVIDER` se controla desde el panel porque en `render.yaml` va con
   `sync: false`; sin esa marca, el Blueprint lo resetearía a `none` en cada
   despliegue y pisaría el valor del panel.
3. Como el despliegue automático está desactivado, lanza un **despliegue manual** del
   último commit de `main` en el mismo servicio Free. No añadas método de pago: la
   cuota gratuita es de 10.000 Neurons/día y, al agotarse, la API devuelve 429 y la
   demo cae al modo determinista.
4. Comprueba `/health`, una consulta normal, una ambigua (p. ej. «¿Cuánto subió la
   cesta de la compra en Madrid en 2024?») y una frase corta (p. ej. «IPC noviembre»).
   Para desactivarlo, vuelve a `LLM_PROVIDER=none` y redespliega manualmente.

## Reversión

Conserva una referencia al commit y al despliegue de Pages que probaron juntos. Vuelve a publicar los archivos de ese commit en Pages y despliega ese mismo commit en Render. Si cambió el dominio de Pages, actualiza primero CORS en Render. Repite la comprobación de salud y una consulta. Para retirar la demo, elimina el servicio y el proyecto Pages desde las cuentas de publicación.

## Alternativas

- Koyeb Free en Fráncfort. Comprueba disponibilidad y requisitos de verificación. Solo con aceptación expresa del propietario. [Documentación de Koyeb](https://www.koyeb.com/docs/reference/instances)
- Cloud Run. Requiere una cuenta de facturación. Solo con aceptación expresa, máximo de una instancia, presupuesto y alertas. Las alertas avisan sobre el gasto. [Precios de Cloud Run](https://cloud.google.com/run/pricing)
- Oracle Cloud Always Free. Requiere operar una VM y revisar la capacidad y políticas de recuperación. [Oracle Cloud Free Tier](https://www.oracle.com/cloud/free/)
