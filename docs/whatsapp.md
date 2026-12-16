# Bot de WhatsApp

El bot de WhatsApp sigue el mismo pipeline que el de Telegram: recibe
el mensaje, reutiliza `execute_query` y responde con el mismo formato
de texto plano, con la fuente oficial. Solo cambia el transporte: la
API de WhatsApp Business (Meta Graph API).

## Configuración

```sh
WHATSAPP_APP_SECRET=<secreto de la app de Meta>
WHATSAPP_VERIFY_TOKEN=<token inventado para verificar el webhook>
WHATSAPP_TOKEN=<token de acceso de la app>
WHATSAPP_PHONE_NUMBER_ID=<id del número de WhatsApp Business>
```

## Webhook

- `GET /whatsapp/webhook`: verificación de Meta. Responde el
  `hub.challenge` solo si `hub.mode=subscribe` y el
  `hub.verify_token` coincide con `WHATSAPP_VERIFY_TOKEN`.
- `POST /whatsapp/webhook`: verifica la firma `X-Hub-Signature-256`
  (HMAC-SHA256 del cuerpo con `WHATSAPP_APP_SECRET`). Sin secreto o
  con firma inválida responde 403 sin procesar nada.

Solo se procesan mensajes de texto entrantes; los estados de entrega y
los mensajes no textuales se ignoran. El límite es el mismo que en la
web (12 consultas por minuto), por remitente. Los comandos `ayuda`,
`inicio` y `hola` devuelven la ayuda; las preguntas de más de 400
caracteres se rechazan. Si faltan `WHATSAPP_TOKEN` o
`WHATSAPP_PHONE_NUMBER_ID`, el mensaje se registra y no se envía, como
hace Telegram sin token.

## Puesta en marcha (pendiente de Fran)

El código está listo y probado con respuestas simuladas, pero el
contrato con la Graph API **no está verificado en vivo**: no hay app
de Meta ni número de WhatsApp Business en este entorno. Para activarlo
hay que:

1. Crear la app en [Meta for Developers](https://developers.facebook.com/)
   y añadir el producto WhatsApp.
2. Obtener el número (de prueba o propio) y su `WHATSAPP_PHONE_NUMBER_ID`.
3. Crear el token de acceso (`WHATSAPP_TOKEN`) y el secreto de la app
   (`WHATSAPP_APP_SECRET`).
4. Configurar el webhook en Meta con la URL pública
   `https://<backend>/whatsapp/webhook`, el `WHATSAPP_VERIFY_TOKEN` y
   la suscripción al campo `messages`.
5. Probar con un mensaje real y comprobar que la respuesta llega con
   la cifra y la fuente oficial, igual que en Telegram.

Ninguna de estas cuentas se crea, se gasta ni se publica desde este
repositorio: todo lo hace Fran con su aprobación.
