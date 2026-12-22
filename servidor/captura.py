# -*- coding: utf-8 -*-
"""Captura de pantalla para el reloj (monitor supletorio).

Todo en Python nativo (ctypes + Pillow): no usa scripts de PowerShell, que el
antivirus bloquea cuando capturan pantalla.
  - listar_ventanas(): ventanas visibles del PC con titulo.
  - capturar(hwnd, ...): JPEG del escritorio (hwnd=0) o de una ventana concreta.
"""

import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32
_user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

_SALTAR = ("Program Manager", "Windows Input Experience", "Setup", "",
           "Experiencia de entrada de Windows", "NVIDIA GeForce Overlay",
           "Configuracion", "Configuración")


def listar_ventanas():
    """Ventanas de nivel superior, visibles y con titulo y tamano razonable."""
    salida = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, lparam):
        if not _user32.IsWindowVisible(hwnd):
            return True
        n = _user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buff = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(hwnd, buff, n + 1)
        titulo = buff.value.strip()
        if not titulo or titulo in _SALTAR:
            return True
        r = wintypes.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(r))
        if (r.right - r.left) < 200 or (r.bottom - r.top) < 100:
            return True
        salida.append({"hwnd": int(hwnd), "titulo": titulo,
                       "min": bool(_user32.IsIconic(hwnd))})
        return True

    _user32.EnumWindows(proto(cb), 0)
    # Primero las no minimizadas, por titulo
    salida.sort(key=lambda v: (v["min"], v["titulo"].lower()))
    return salida


def listar_pantallas():
    """Monitores fisicos por separado (no el escritorio entero). Principal primero."""
    mons = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.POINTER(wintypes.RECT), ctypes.c_double)

    def cb(h, hdc, lprc, lp):
        r = lprc.contents
        mons.append((r.left, r.top, r.right, r.bottom))
        return True

    try:
        _user32.SetProcessDPIAware()
    except Exception:
        pass
    _user32.EnumDisplayMonitors(0, 0, proto(cb), 0)

    def es_principal(m):
        return m[0] <= 0 < m[2] and m[1] <= 0 < m[3]

    mons.sort(key=lambda m: (not es_principal(m), m[0]))
    salida = []
    for i, m in enumerate(mons):
        salida.append({"mon": i, "bbox": [m[0], m[1], m[2], m[3]],
                       "titulo": "Pantalla " + str(i + 1) + (" (principal)" if es_principal(m) else "")})
    return salida


def region(tipo, idn):
    """Rectangulo (left,top,right,bottom) de un monitor (tipo='mon') o ventana (tipo='hwnd')."""
    if tipo == "mon":
        ps = listar_pantallas()
        if 0 <= idn < len(ps):
            return tuple(ps[idn]["bbox"])
        return None
    if idn and _user32.IsWindow(wintypes.HWND(idn)):
        r = wintypes.RECT()
        _user32.GetWindowRect(wintypes.HWND(idn), ctypes.byref(r))
        return (r.left, r.top, r.right, r.bottom)
    return None


def click(x, y, doble=False, derecho=False):
    """Mueve el raton a (x,y) absoluto en el escritorio y hace clic."""
    try:
        _user32.SetProcessDPIAware()
    except Exception:
        pass
    _user32.SetCursorPos(int(x), int(y))
    LD, LU, RD, RU = 0x0002, 0x0004, 0x0008, 0x0010
    d, u = (RD, RU) if derecho else (LD, LU)
    _user32.mouse_event(d, 0, 0, 0, 0)
    _user32.mouse_event(u, 0, 0, 0, 0)
    if doble:
        _user32.mouse_event(d, 0, 0, 0, 0)
        _user32.mouse_event(u, 0, 0, 0, 0)
    return True


def capturar(hwnd=0, mon=None, max_ancho=800, calidad=65):
    """Devuelve bytes JPEG: un monitor (mon=indice) o una ventana (hwnd)."""
    from PIL import ImageGrab
    import io
    bbox = None
    if mon is not None:
        ps = listar_pantallas()
        if 0 <= mon < len(ps):
            bbox = tuple(ps[mon]["bbox"])
    elif hwnd and _user32.IsWindow(wintypes.HWND(hwnd)) and not _user32.IsIconic(wintypes.HWND(hwnd)):
        r = wintypes.RECT()
        _user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
        if (r.right - r.left) > 0 and (r.bottom - r.top) > 0:
            bbox = (r.left, r.top, r.right, r.bottom)
    img = ImageGrab.grab(bbox=bbox, all_screens=True)
    w, h = img.size
    if w > max_ancho and w > 0:
        img = img.resize((max_ancho, max(1, int(h * max_ancho / w))))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=calidad)
    return buf.getvalue()


if __name__ == "__main__":
    vs = listar_ventanas()
    print("Ventanas:", len(vs))
    for v in vs[:12]:
        print(("  [min] " if v["min"] else "        ") + str(v["hwnd"]) + "  " + v["titulo"][:60])
    datos = capturar(0)
    print("Captura escritorio:", len(datos) // 1024, "KB")
    if vs:
        prim = next((v for v in vs if not v["min"]), vs[0])
        d2 = capturar(prim["hwnd"])
        print("Captura ventana '" + prim["titulo"][:30] + "':", len(d2) // 1024, "KB")
