# Reloj Claude: diseño

Fecha: 22/12/2026. Aparato: Xiaomi Mi Smart Clock X04G.

## Qué se quiere y por qué
Decir «OK Claude» al reloj, en vez de «OK Google», y que Claude haga cosas en el ordenador de Victor. Además, cambiar lo que se ve en la pantalla táctil.

## Objetivos
- Copia completa del firmware original antes de cualquier cambio.
- «OK Claude» se detecta en el propio reloj, sin enviar audio fuera hasta oírlo.
- La orden llega al PC, Claude Code la ejecuta y el reloj contesta en voz alta.
- Pantalla propia: hora, estado de Claude, confirmaciones y botones.

## Fuera de alcance
- Escribir un sistema operativo desde cero.
- Mantener el asistente de Google.
- Funcionar con el PC apagado o fuera de casa.

## Lo que lo convertiría en un fracaso
- Reloj inservible y sin copia con la que recuperarlo.
- Que cualquiera en la habitación o en la red pueda borrar, enviar o comprar algo.
- Que salte solo a menudo o que obligue a repetir la frase.

## Datos del aparato (fuentes de la comunidad, sin verificar en esta unidad)
- MediaTek MT8167A, 1 GB de RAM, eMMC de 4 GB, Android 10 (Android Things).
- Arranque normal: USB 0E8D:2008 «X04G». Con volumen +: modo BROM 0E8D:0003 durante unos 5 segundos.
- El desbloqueo borra los datos de usuario.
- Fuente principal: https://github.com/Informatic/xiaomi-x04g-research

## Enfoques
1. **Firmware original modificado (elegido).** Se desbloquea, se parchea `boot` para tener ADB/root y se instala una app propia. Conserva los controladores originales y toca pocas particiones.
2. **LineageOS.** Sistema más limpio, pero hay usuarios con problemas de wifi y no se ha confirmado el micrófono. Plan B.
3. **Sin tocar el reloj.** El PC escucha con su propio micrófono. Sin riesgo, pero no usa el reloj, que es lo que se pide.

Victor aprobó el enfoque 1 el 22/12/2026.

## Partes
### App del reloj (Android)
- Arranca sola como pantalla principal y sustituye a la de Google.
- Detector local de «OK Claude».
- Graba hasta que hay silencio, envía el audio al PC y reproduce la respuesta.

### Pantalla táctil
```
+----------------------------------+
|  mar 22 dic                wifi  |
|                                  |
|            18:42                 |
|                                  |
|  [Hablar]  [Alarma]  [Silencio]  |
+----------------------------------+

  Escuchando: onda de sonido
  Pensando:   texto de lo que ha entendido
  Respuesta:  texto + voz
  Confirmar:  «¿Borro 3 archivos?»  [Sí] [No]
```
- El botón Hablar sirve también si falla la detección por voz.
- El aspecto final se decide con Victor viendo bocetos.

### Programa del PC (C#/.NET, convenciones de Victor)
- Recibe el audio por la red local, lo pasa a texto en local, llama a Claude Code y devuelve texto y voz.
- Se añade a `MisApps\apps.json` cuando exista.

### Seguridad
- Emparejamiento con clave propia entre reloj y PC; se rechaza cualquier otro aparato.
- Solo red de casa.
- Consultar y abrir programas va directo. Borrar, enviar, publicar o comprar exige confirmación.
- El ADB sin autorización y la consola remota del puerto 1337 que deja el script de la comunidad se cierran.

## Orden de trabajo
1. Copia: volcado de particiones y zonas de arranque, dos veces, comparando SHA-256.
2. Prueba de «OK Claude» con la voz de Victor.
3. **Parada: pedir permiso a Victor antes de desbloquear, porque borra el reloj.**
4. Desbloqueo, ADB y prueba de micrófono, altavoz y pantalla.
5. App del reloj y programa del PC.

## A decidir por quien lo construya
Motor de detección de la frase, motor de voz a texto, voz de respuesta y protocolo de red.

## Prototipo de interfaz (22/12/2026, madrugada)
Maqueta interactiva en `prototipo/index.html` (480×480, se abre en el navegador). Hecha mientras corría la copia, a petición de Victor ("sorpréndeme con una interfaz"). Datos de ejemplo, sin conexiones reales todavía. Secciones:
- **Inicio:** reloj en vivo, fecha, clima, 4 teclas y micro de "OK Claude".
- **Luces (Google Home):** interruptores por estancia + "todas".
- **Casa (Home Assistant):** escenas, sensores (temp/humedad/puerta), enchufe.
- **Spotify:** carátula, pista, controles y barra de progreso.
- **Mis Apps:** lista con interruptor para activar/desactivar cada app del PC (de apps.json).
- **OK Claude:** overlay con escuchando → pensando → respuesta, y variante con confirmación (Sí/No) para acciones delicadas.

### Alcance ampliado pendiente de cablear (tras desbloquear reloj)
Cada "conexión" real es trabajo aparte: Spotify (API/Spotify Connect), Google Home (luces), Home Assistant (API local), control de MisApps (arrancar/parar procesos en el PC), y voz "OK Claude" (detección local + puente al PC con Claude). El prototipo fija el aspecto y el flujo; luego se decide tecnología por cada integración.
