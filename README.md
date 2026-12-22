# Reloj Claude

Convierte un **Xiaomi Mi Smart Clock (X04G)** en un reloj inteligente con **tu propia app**, sin perder el "OK Google" de fábrica. Añade un menú propio (Casa, Mis Apps y Pantalla) al que entras con un gesto, y una función **"Pantalla"** que convierte el reloj en un **monitor supletorio táctil** de tu PC: ves cualquier monitor o ventana del ordenador en el reloj y, al tocar la imagen, haces clic de verdad en el PC.

![Interfaz del Reloj Claude](docs/img/reloj-home.jpg)

> A la izquierda, la cara de fábrica de Google sigue intacta ("OK Google" funciona); a la derecha, la app propia.

![El reloj con la cara de Google de fábrica](docs/img/reloj-dispositivo.png)

---

## ⚠️ Aviso

Esto modifica el firmware de un dispositivo (acceso root). Hazlo **bajo tu responsabilidad**: puedes perder la garantía o dejar el reloj inservible si algo sale mal. Es un proyecto **personal y experimental**, no un producto. No hay ninguna clave ni dato privado en este repositorio.

---

## ¿Qué hace?

- **Mantiene "OK Google"** y la cara de reloj original de fábrica.
- Con un **doble clic en el botón de subir volumen** abre una app propia (WebView) con un menú:
  - **Casa** — panel de Home Assistant.
  - **Mis Apps** — lanzador de tus aplicaciones del PC.
  - **Pantalla** — monitor supletorio del PC (ver abajo).
- **Pantalla (monitor supletorio táctil):** lista tus **monitores** (uno a uno) y las **ventanas abiertas** del PC (Discord, Teams, etc.). Eliges una y se ve en el reloj como una imagen que se refresca. Como la pantalla es **táctil**, al tocar la imagen el ratón del PC se mueve a ese punto y **hace clic**.

## Cómo funciona (arquitectura)

```
┌─────────────────────────┐        WiFi (red local)        ┌──────────────────────────┐
│   Reloj (Android 10)     │  ───────────────────────────▶  │   PC (Windows)           │
│                          │                                │                          │
│  • App WebView           │   GET /api/pantalla/ventanas   │  servidor_reloj.py       │
│    (reloj.html)          │   GET /api/pantalla/captura    │   (puente HTTP, :5055)    │
│  • Detector de botón     │   POST /api/pantalla/click     │  captura.py              │
│    (doble VolumeUp)      │                                │   (captura + clic, PIL)  │
└─────────────────────────┘                                └──────────────────────────┘
```

- **En el reloj:** una app Android muy ligera que solo muestra una `WebView` con `reloj.html`, y un pequeño detector que, al pulsar dos veces *subir volumen*, abre esa app sobre la cara de Google.
- **En el PC:** un servidor puente en Python (solo biblioteca estándar) que lista monitores/ventanas, los captura como imágenes y recibe los clics del reloj. La captura y el clic se hacen con **Pillow + ctypes** (nativo), porque Windows Defender bloquea los scripts de PowerShell que capturan la pantalla.

## Requisitos

- Xiaomi Mi Smart Clock **X04G** (MT8167A, Android 10, `armeabi-v7a`, pantalla 800×480) con acceso **root** por adb.
- **PC Windows** en la misma red WiFi, con **Python 3** y **Pillow** (`pip install pillow`).
- Herramientas de Android (`adb`) y, para compilar la app, el **SDK de Android** (se compila a mano, sin Gradle).

## Montaje paso a paso

### 1. La app del reloj

Se compila **a mano** (sin Gradle). El script `build_app.sh` (no incluido; tuyo según tu SDK) compila `app/` y genera `RelojClaude.apk`. Instálalo conservando los datos:

```bash
adb install -r RelojClaude.apk
```

> `install -r` reinstala **sin borrar** los datos de la app. Solo una desinstalación completa los borra.

### 2. El botón para entrar (doble subir-volumen)

Un pequeño script detecta el doble clic de *subir volumen* y abre la app sobre la cara de Google. En un dispositivo con Magisk se arranca desde `service.d` en el arranque. El detector (`claude_btn.sh`) y el script de arranque van en `/data/adb/` del reloj (ejemplos en `docs/`).

### 3. El servidor puente (PC)

```bash
cd servidor
copy config.example.json config.json   # y edítalo a tu gusto
python servidor_reloj.py
```

El reloj llama al PC por su **IP local**. Cámbiala en `app/src/main/assets/reloj.html` y en `WakeService.java` (constante `PCBASE`) por la IP de tu PC.

## La función "Pantalla" en detalle

1. El reloj pide `GET /api/pantalla/ventanas` y muestra tus **monitores** (principal primero) y tus **ventanas abiertas**.
2. Al elegir uno, pide la imagen con `GET /api/pantalla/captura?mon=N` (un monitor) o `?hwnd=N` (una ventana) y la refresca cada ~1 s.
3. Al **tocar** la imagen, el reloj calcula la posición relativa (0..1) teniendo en cuenta el margen de la imagen y envía `POST /api/pantalla/click`. El PC traduce eso a coordenadas absolutas y mueve el ratón + clic (`SetCursorPos` + `mouse_event`).

> Una ventana se captura por su rectángulo en pantalla: si está tapada por otra, se verá la de encima.

## Seguridad

- El repositorio **no contiene ninguna clave**. La configuración con secretos va en `servidor/config.json`, que está **excluido** por `.gitignore` (hay un `config.example.json` de plantilla).
- Hay un endpoint opcional para ejecutar tareas en el PC que está **desactivado por defecto**: solo funciona si pones `claude_activo: true` **y** una `claude_clave`, y el reloj debe enviar esa misma clave en la cabecera `X-Clave`. Así nadie más de la red puede usarlo.
- Pensado **solo para red local**.

## Estructura del repositorio

```
RelojClaude/
├── app/                      La app Android (WebView)
│   └── src/main/
│       ├── assets/reloj.html     Toda la interfaz (HTML/CSS/JS)
│       ├── java/.../WebViewActivity.java
│       ├── java/.../WakeService.java
│       └── AndroidManifest.xml
├── servidor/                 El puente en el PC (Python, sin dependencias salvo Pillow)
│   ├── servidor_reloj.py
│   ├── captura.py                Captura de pantalla/ventanas y clic (Pillow + ctypes)
│   └── config.example.json       Plantilla de configuración (copia a config.json)
├── prototipo/                Prototipo de la interfaz para probar en el navegador
├── docs/                     Diseño e imágenes
└── .gitignore                Excluye claves, APK, imágenes de firmware y el modelo de voz
```

## Nota sobre la voz

El proyecto incluye un experimento de control por voz offline (motor Vosk) que quedó **desactivado**: el reconocimiento en el propio reloj era poco fiable. El código sigue en el repositorio por si se retoma con un reconocedor mejor; el uso normal es **por el botón**.

---

Hecho por [vsaainz](https://github.com/vsaainz) como proyecto personal.
