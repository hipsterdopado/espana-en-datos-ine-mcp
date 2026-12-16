# Bot de Telegram

La demo se puede consumir desde Telegram sin servicios nuevos: el bot vive
dentro del mismo FastAPI del backend y se sirve por webhook en
`POST /telegram/webhook`. Reutiliza el pipeline de `/api/query` (enrutador
determinista + planificador Workers AI ante ambigüedad) y responde con la
respuesta, la interpretación, los valores clave de la serie y la fuente
oficial del INE. Cuando la consulta devuelve datos, envía además el gráfico
como foto y el CSV con las observaciones (mismas columnas que la exportación
de la web). Si la consulta falla, solo llega el texto del error.

## 1. Crear el bot con BotFather

1. En Telegram, abre [@BotFather](https://t.me/BotFather) y envía `/newbot`.
2. Elige un nombre y un usuario para el bot (debe terminar en `bot`).
3. BotFather devuelve el **token del bot**. Guárdalo: solo se muestra una vez
   y nunca va en el repositorio, ni en Pages, ni en ningún archivo.
4. Genera un secreto para el webhook, por ejemplo con:
   `openssl rand -hex 32`. Guárdalo junto al token.

## 2. Variables en Render

En el servicio `espana-en-datos`, añade dos variables de entorno:

- `TELEGRAM_BOT_TOKEN`: el token de BotFather.
- `TELEGRAM_WEBHOOK_SECRET`: el secreto generado.

En `render.yaml` van con `sync: false`, como `LLM_PROVIDER`: el panel manda
y el Blueprint no las pisa. Sin `TELEGRAM_BOT_TOKEN` el webhook responde
200 pero no envía mensajes (queda registrado en el log); sin
`TELEGRAM_WEBHOOK_SECRET` el webhook responde 403 a todo.

## 3. Fijar el webhook

Con el servicio desplegado y las variables puestas, fija el webhook (una
sola vez; Telegram lo conserva):

```sh
curl -X POST "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook" \
  -H 'Content-Type: application/json' \
  -d '{"url": "https://espana-en-datos.onrender.com/telegram/webhook",
       "secret_token": "<TELEGRAM_WEBHOOK_SECRET>"}'
```

Comprueba que responde `{"ok":true}`. Para ver el webhook actual:

```sh
curl "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/getWebhookInfo"
```

Para quitarlo (el bot deja de recibir mensajes):

```sh
curl -X POST "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/deleteWebhook"
```

## 4. Probar

1. Abre el bot en Telegram y envía `/start`: debe responder con la ayuda y
   los ejemplos.
2. Envía una pregunta normal, p. ej. `¿Cuál es la población de España en 2025?`
3. Envía una ambigua, p. ej. `¿Cuánto subió la cesta de la compra en Madrid en 2024?`
   Debe resolverla igual que la web (Madrid: 1,7 % en diciembre de 2024, con
   fuente del INE).
4. Si el bot no responde, revisa en Render los logs del servicio buscando
   `Telegram` y comprueba que el webhook apunta a la URL correcta con
   `getWebhookInfo`.

## Comportamiento y límites

- Solo se procesan mensajes con texto. Fotos, audios, stickers y demás
  updates se ignoran con un 200.
- `/start` y `/help` devuelven la ayuda. Preguntas de más de 400 caracteres
  se rechazan con un mensaje.
- Límite de ritmo: el mismo que la web (`RATE_PER_MINUTE`, 12 por defecto),
  por chat en vez de por IP. Al superarlo, el bot avisa y pide esperar.
- Los mensajes de más de 4096 caracteres se parten en varios envíos.
- Ante ambigüedad o error del INE, el bot devuelve el mismo mensaje
  comprensible que la web (nunca una traza ni un error técnico).
- El secreto del webhook se comprueba con comparación en tiempo constante;
  un secreto inválido o ausente devuelve 403 sin procesar el update.
- Render Free se duerme tras 15 minutos sin tráfico: el primer mensaje tras
  ese tiempo puede tardar unos segundos en despertar el servicio, igual que
  la web. Telegram reintenta el update si el webhook no responde a tiempo;
  el bot no guarda estado, así que un reintento solo repite la misma
  consulta.
