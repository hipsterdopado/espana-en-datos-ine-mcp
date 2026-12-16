# Voz con ElevenLabs (V2.1, condicionada)

La voz es la fase final condicionada de la V2: solo se activa si Fran
aprueba expresamente la cuenta, la cuota y las condiciones vigentes.
Sin esa aprobación, el código está listo pero desactivado, y la
experiencia escrita funciona sin ella.

## Qué hace

- `POST /api/voice/ask`: recibe un audio (campo `audio`, hasta 5 MB),
  lo transcribe con Scribe y envía el texto al mismo planificador de
  siempre. Devuelve la transcripción y el resultado de la consulta.
- `POST /api/voice/speak`: recibe `{"answer", "interpretation"}` de un
  resultado ya validado y devuelve el audio MP3 del resumen. La voz
  solo resume esos dos campos: no redacta cifras ni conclusiones
  propias, y no introduce filtros distintos de los mostrados.
- `GET /api/voice/status`: dice si la voz está configurada, sin
  exponer ningún secreto.

Si la transcripción supera los 400 caracteres, se rechaza como las
preguntas escritas largas. Si la voz falla o no hay cuota, la consulta
escrita sigue disponible.

## Configuración

```sh
ELEVENLABS_API_KEY=<clave de ElevenLabs>
ELEVENLABS_VOICE_ID=<id de la voz elegida en ElevenLabs>
```

Sin clave, `ask` devuelve 503 `voice_unavailable`; sin clave o sin
voz, `speak` devuelve lo mismo. Una clave no válida devuelve 502 con
un mensaje genérico (la clave nunca se registra ni se devuelve). No se
graban ni almacenan audios por defecto: el audio se transcribe y se
descarta.

## Estado de verificación

El contrato con la API de ElevenLabs está implementado según su
documentación pública (Speech-to-Text con el modelo Scribe y
Text-to-Speech con voz por identificador), pero **no verificado en
vivo en esta fase**: no hay clave ni cuenta de ElevenLabs disponible en
este entorno, y no se ha hecho ninguna llamada real a ElevenLabs. Antes
de activar la voz en producción hay que:

1. Crear la cuenta y la clave en ElevenLabs y elegir la voz.
2. Verificar los límites y el coste vigentes en la documentación
   oficial (plan gratuito, cuota mensual y precio por carácter).
3. Probar `ask` y `speak` contra la API real con una pregunta de un
   dominio verificado y comprobar que la transcripción y el audio
   corresponden al resultado mostrado.
4. Confirmar los requisitos de atribución o consentimiento vigentes,
   si los hay, antes de exponer la voz públicamente.

Las pruebas de esta fase usan respuestas simuladas de la API: cubren
el cableado, los estados de error y que el resumen hablado solo usa
campos validados, no la integración real.
