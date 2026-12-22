# -*- coding: utf-8 -*-
"""
Servidor puente de Reloj Claude.

Corre en el PC de Victor y hace de puente entre el reloj (Mi Smart Clock X04G)
y el PC: lista y arranca/para las apps de MisApps, y (cuando se configure)
Home Assistant. Pensado para la red local de casa.

- Sin dependencias: solo biblioteca estandar de Python 3.
- Pone cabeceras CORS para que el WebView del reloj (origen file://) pueda llamar.
- Proxy hacia el lanzador MisApps (http://localhost:5050) para no tocar esa app
  ni pelear con CORS desde el reloj.

Arranque:  python servidor_reloj.py
Config:    config.json  (ver config.example.json). Si no existe, usa valores por defecto.
"""

import json
import os
import sys
import subprocess
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RAIZ = os.path.dirname(os.path.abspath(__file__))

CONFIG_DEF = {
    "puerto": 5055,
    "misapps_url": "http://localhost:5050",
    "ha_url": "",       # p.ej. http://192.168.1.50:8123  (tu Raspberry de Home Assistant)
    "ha_token": "",     # token de acceso de larga duracion de Home Assistant
    "asset": os.path.join(RAIZ, "..", "app", "src", "main", "assets", "reloj.html"),
    # --- "Oye Claude": lanza Claude Code en el PC (como el bot de Telegram) ---
    "claude_exe": "claude",   # ruta a claude.exe; o "claude" si esta en el PATH
    "claude_cwd": ".",        # carpeta de trabajo para Claude Code
    "claude_timeout": 120,   # segundos maximos por orden de voz
    # Seguridad: desactivado hasta que pongas una clave en config.json. El reloj debe
    # mandar esa misma clave (cabecera X-Clave) o la peticion se rechaza. Asi nadie mas
    # de la red puede ejecutar Claude Code en el PC.
    "claude_activo": False,
    "claude_clave": "",
    # Tocar la imagen del reloj mueve el raton y hace clic en el PC. Solo red local.
    "pantalla_clicks": True,
}


def cargar_config():
    cfg = dict(CONFIG_DEF)
    ruta = os.path.join(RAIZ, "config.json")
    if os.path.exists(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as e:
            print("Aviso: config.json no se pudo leer:", e)
    return cfg


CFG = cargar_config()


def http_json(metodo, url, cabeceras=None, cuerpo=None, timeout=8):
    """Peticion HTTP sencilla; devuelve (codigo, texto)."""
    datos = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
    req = urllib.request.Request(url, data=datos, method=metodo)
    for k, v in (cabeceras or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.getcode(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, str(e)


class Handler(BaseHTTPRequestHandler):
    server_version = "RelojClaude/1.0"

    # -------- utilidades de respuesta --------
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")

    def responder(self, codigo, obj, es_texto=False):
        cuerpo = obj if es_texto else json.dumps(obj, ensure_ascii=False)
        datos = cuerpo.encode("utf-8")
        self.send_response(codigo)
        self._cors()
        self.send_header("Content-Type",
                         "text/html; charset=utf-8" if es_texto else "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def log_message(self, *a):
        pass  # silencioso

    # -------- CORS preflight --------
    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    # -------- GET --------
    def do_GET(self):
        ruta = self.path.split("?")[0]
        if ruta in ("/", "/reloj.html"):
            return self.servir_asset()
        if ruta == "/health":
            return self.responder(200, {"ok": True, "pc": "Victor", "puerto": CFG["puerto"]})
        if ruta == "/api/apps":
            return self.api_apps()
        if ruta == "/api/ha/states":
            return self.api_ha_states()
        if ruta == "/api/pantalla/ventanas":
            return self.api_pantalla_ventanas()
        if ruta == "/api/pantalla/captura":
            return self.api_pantalla_captura()
        return self.responder(404, {"error": "ruta no encontrada", "ruta": ruta})

    # -------- POST --------
    def do_POST(self):
        ruta = self.path.split("?")[0]
        partes = [p for p in ruta.split("/") if p]
        # /api/apps/<id>/arrancar  |  /api/apps/<id>/parar
        if len(partes) == 4 and partes[0] == "api" and partes[1] == "apps" and partes[3] in ("arrancar", "parar"):
            return self.api_apps_accion(partes[2], partes[3])
        if ruta == "/api/ha/toggle":
            return self.api_ha_toggle()
        # /api/pantalla/escritorio  -> muestra el escritorio del PC
        if ruta == "/api/pantalla/escritorio":
            return self.api_pantalla_escritorio()
        if ruta == "/api/pantalla/click":
            return self.api_pantalla_click()
        # /api/claude  -> "Oye Claude": lanza Claude Code con la orden de voz
        if ruta == "/api/claude":
            return self.api_claude()
        return self.responder(404, {"error": "ruta no encontrada", "ruta": ruta})

    def _leer_cuerpo(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        return self.rfile.read(n).decode("utf-8", "replace") if n else ""

    # -------- Mis Apps (proxy a MisApps) --------
    def api_apps(self):
        codigo, texto = http_json("GET", CFG["misapps_url"].rstrip("/") + "/api/apps")
        if codigo == 200:
            try:
                return self.responder(200, {"online": True, "apps": json.loads(texto)})
            except Exception:
                return self.responder(200, {"online": True, "apps_raw": texto})
        # MisApps apagado o no accesible
        return self.responder(200, {"online": False, "apps": [],
                                    "error": "El lanzador MisApps (5050) no responde. Arrancalo en el PC."})

    def api_apps_accion(self, strId, accion):
        url = CFG["misapps_url"].rstrip("/") + "/api/apps/" + strId + "/" + accion
        codigo, texto = http_json("POST", url, cabeceras={"X-MisApps": "1", "Content-Length": "0"})
        if codigo == 200:
            try:
                return self.responder(200, {"ok": True, "resultado": json.loads(texto)})
            except Exception:
                return self.responder(200, {"ok": True, "resultado": texto})
        return self.responder(200, {"ok": False, "codigo": codigo, "error": texto})

    # -------- Home Assistant (cuando se configure) --------
    def _ha_listo(self):
        return bool(CFG.get("ha_url")) and bool(CFG.get("ha_token"))

    def api_ha_states(self):
        if not self._ha_listo():
            return self.responder(200, {"configurado": False,
                                        "error": "Home Assistant sin configurar. Pon ha_url y ha_token en config.json."})
        url = CFG["ha_url"].rstrip("/") + "/api/states"
        codigo, texto = http_json("GET", url, cabeceras={"Authorization": "Bearer " + CFG["ha_token"]})
        if codigo != 200:
            return self.responder(200, {"configurado": True, "ok": False, "codigo": codigo, "error": texto})
        try:
            estados = json.loads(texto)
        except Exception:
            return self.responder(200, {"configurado": True, "ok": False, "error": "respuesta HA no valida"})
        # Nos quedamos con luces, enchufes e interruptores (incluye los de Google/Nest que HA ya ve)
        utiles = []
        for e in estados:
            ent = e.get("entity_id", "")
            if ent.split(".")[0] in ("light", "switch", "fan", "climate", "media_player", "scene"):
                utiles.append({
                    "entity_id": ent,
                    "nombre": e.get("attributes", {}).get("friendly_name", ent),
                    "estado": e.get("state"),
                    "dominio": ent.split(".")[0],
                })
        return self.responder(200, {"configurado": True, "ok": True, "dispositivos": utiles})

    def api_ha_toggle(self):
        if not self._ha_listo():
            return self.responder(200, {"ok": False, "error": "Home Assistant sin configurar."})
        try:
            body = json.loads(self._leer_cuerpo() or "{}")
            entity = body["entity_id"]
        except Exception:
            return self.responder(400, {"ok": False, "error": "falta entity_id"})
        dominio = entity.split(".")[0]
        url = CFG["ha_url"].rstrip("/") + "/api/services/" + dominio + "/toggle"
        codigo, texto = http_json("POST", url,
                                  cabeceras={"Authorization": "Bearer " + CFG["ha_token"],
                                             "Content-Type": "application/json"},
                                  cuerpo=json.dumps({"entity_id": entity}))
        return self.responder(200, {"ok": codigo == 200, "codigo": codigo})

    # -------- "Oye Claude": Claude Code con la orden de voz --------
    def api_claude(self):
        # Seguridad: solo si esta activado y la clave coincide (si no, nadie de la red lo usa).
        if not CFG.get("claude_activo") or not CFG.get("claude_clave"):
            return self.responder(403, {"ok": False,
                "respuesta": "La voz de Claude esta desactivada. Activala en config.json."})
        if self.headers.get("X-Clave", "") != CFG["claude_clave"]:
            return self.responder(403, {"ok": False, "respuesta": "Clave incorrecta."})
        try:
            body = json.loads(self._leer_cuerpo() or "{}")
            texto = (body.get("texto") or "").strip()
        except Exception:
            return self.responder(400, {"ok": False, "respuesta": "No te he entendido."})
        if not texto:
            return self.responder(400, {"ok": False, "respuesta": "No he oido nada."})

        instrucciones = (
            "Victor te habla por voz desde su reloj inteligente (la transcripcion puede tener errores; "
            "'arroba' es @ y 'punto' es '.'). Responde SIEMPRE en espanol y MUY breve (1-3 frases cortas), "
            "pensado para leerse y oirse en una pantalla pequena. No uses AskUserQuestion: si necesitas que "
            "Victor elija, dilo en una frase y termina. Si algo necesita permiso, pidelo normalmente: a Victor "
            "le llegara un boton al movil.")
        # Permisos "preguntar": lo seguro se hace solo; lo peligroso (borrar, enviar, Bash libre, salir del
        # repo...) le pide permiso a Victor por Telegram (el gancho lo ve por BOT_TELEGRAM_TAREA=1).
        herramientas = ["Read", "Glob", "Grep", "Edit", "Write", "MultiEdit", "NotebookEdit",
                        "TodoWrite", "WebSearch", "WebFetch", "Skill", "ToolSearch"]
        args = [CFG["claude_exe"], "-p", texto, "--output-format", "json",
                "--append-system-prompt", instrucciones,
                "--permission-mode", "default", "--allowedTools", *herramientas]
        entorno = {k: v for k, v in os.environ.items()
                   if not (k.startswith("CLAUDE") or k == "ANTHROPIC_BASE_URL")}
        entorno["BOT_TELEGRAM_TAREA"] = "1"
        try:
            p = subprocess.run(args, cwd=CFG["claude_cwd"], env=entorno,
                               stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, encoding="utf-8", errors="replace",
                               timeout=int(CFG.get("claude_timeout", 120)))
        except subprocess.TimeoutExpired:
            return self.responder(200, {"ok": False, "respuesta": "Se me acabo el tiempo, Victor."})
        except Exception as e:
            return self.responder(200, {"ok": False, "respuesta": "No he podido arrancar: " + str(e)})
        try:
            res = json.loads(p.stdout)
            respuesta = (res.get("result") or "").strip() or "Hecho."
            ok = not res.get("is_error")
        except Exception:
            respuesta = (p.stdout or p.stderr or "").strip()[:400] or "No he podido responder."
            ok = False
        return self.responder(200, {"ok": ok, "respuesta": respuesta})

    # -------- Pantalla del PC (monitor supletorio) --------
    def responder_bytes(self, codigo, datos, tipo):
        self.send_response(codigo)
        self._cors()
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(datos)

    def api_pantalla_ventanas(self):
        try:
            import captura
            pantallas = [{"mon": p["mon"], "titulo": p["titulo"]} for p in captura.listar_pantallas()]
            return self.responder(200, {"ok": True, "pantallas": pantallas,
                                        "ventanas": captura.listar_ventanas()})
        except Exception as e:
            return self.responder(200, {"ok": False, "error": str(e), "pantallas": [], "ventanas": []})

    def api_pantalla_captura(self):
        from urllib.parse import urlparse, parse_qs
        hwnd = 0
        mon = None
        try:
            q = parse_qs(urlparse(self.path).query)
            if q.get("mon"):
                mon = int(q["mon"][0])
            else:
                hwnd = int((q.get("hwnd") or ["0"])[0])
        except Exception:
            hwnd, mon = 0, None
        try:
            import captura
            datos = captura.capturar(hwnd=hwnd, mon=mon, max_ancho=800, calidad=60)
            return self.responder_bytes(200, datos, "image/jpeg")
        except Exception as e:
            return self.responder(200, {"ok": False, "error": str(e)})

    def api_pantalla_click(self):
        if not CFG.get("pantalla_clicks", True):
            return self.responder(403, {"ok": False, "error": "clicks desactivados"})
        try:
            body = json.loads(self._leer_cuerpo() or "{}")
            tipo = body.get("tipo", "mon")
            idn = int(body.get("id", 0))
            fx = float(body.get("fx"))
            fy = float(body.get("fy"))
        except Exception:
            return self.responder(400, {"ok": False, "error": "faltan datos"})
        if not (0 <= fx <= 1 and 0 <= fy <= 1):
            return self.responder(400, {"ok": False, "error": "fuera de rango"})
        try:
            import captura
            reg = captura.region(tipo, idn)
            if not reg:
                return self.responder(200, {"ok": False, "error": "sin region"})
            x = reg[0] + fx * (reg[2] - reg[0])
            y = reg[1] + fy * (reg[3] - reg[1])
            captura.click(x, y, bool(body.get("doble")), bool(body.get("derecho")))
            return self.responder(200, {"ok": True, "x": int(x), "y": int(y)})
        except Exception as e:
            return self.responder(200, {"ok": False, "error": str(e)})

    def api_pantalla_escritorio(self):
        """Muestra el escritorio del PC (minimiza todas las ventanas)."""
        try:
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command",
                 "(New-Object -ComObject Shell.Application).MinimizeAll()"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return self.responder(200, {"ok": True, "detalle": "escritorio del PC"})
        except Exception as e:
            return self.responder(200, {"ok": False, "error": str(e)})

    # -------- servir la UI (util para probar desde un navegador) --------
    def servir_asset(self):
        ruta = os.path.abspath(CFG["asset"])
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as f:
                return self.responder(200, f.read(), es_texto=True)
        return self.responder(404, "<h1>reloj.html no encontrado</h1>", es_texto=True)


def main():
    puerto = int(CFG.get("puerto", 5055))
    srv = ThreadingHTTPServer(("0.0.0.0", puerto), Handler)
    print("Servidor Reloj Claude en http://0.0.0.0:%d  (reloj: http://192.168.1.213:%d)" % (puerto, puerto))
    print("MisApps:", CFG["misapps_url"], "| Home Assistant:", "configurado" if (CFG.get("ha_url") and CFG.get("ha_token")) else "sin configurar")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
