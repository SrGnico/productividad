"""
Productividad para Windows.

App de bandeja del sistema (junto al reloj):
  - Doble clic en el icono o el atajo de teclado: ENCENDER/APAGAR.
  - Clic derecho: Configuración, ver registro, salir.

La configuración se guarda en %APPDATA%\\Productividad\\config.json
"""
import ctypes
import json
import logging
import os
import queue
import random
import sys
import threading
import time
import tkinter as tk
import winreg
from tkinter import messagebox, ttk

import pyautogui
import pystray
from PIL import Image, ImageDraw
from pynput import keyboard

APP = "Productividad"
DIR_DATOS = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP)
RUTA_CONFIG = os.path.join(DIR_DATOS, "config.json")
RUTA_LOG = os.path.join(DIR_DATOS, "productividad.log")
CLAVE_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"

os.makedirs(DIR_DATOS, exist_ok=True)
logging.basicConfig(
    filename=RUTA_LOG,
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    encoding="utf-8",
)
log = logging.getLogger(APP)

pyautogui.FAILSAFE = False

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
DEFAULTS = {
    "atajo": "<ctrl>+<alt>+p",   # atajo global para encender/apagar
    "iniciar_activo": False,      # arrancar ya encendido al abrir la app
    "iniciar_con_windows": False, # abrir la app al iniciar sesión
    "notificaciones": True,       # aviso al encender/apagar
    "evitar_suspension": True,    # que no se apague la pantalla ni se suspenda
    "ritmo": 1.0,                 # multiplica todas las pausas (0.5 = más rápido)
    "pausa_maxima": 15,           # ninguna pausa supera esto (segundos)
    "margen": 100,                # píxeles a evitar en los bordes de la pantalla
    "cambiar_pestana": True,      # enviar Ctrl+Tab de vez en cuando
    "pestana_min": 6,             # minutos mínimos entre Ctrl+Tab
    "pestana_max": 16,            # minutos máximos entre Ctrl+Tab
    "usar_shift": True,           # pulsar Shift de vez en cuando
}


def cargar_config():
    cfg = dict(DEFAULTS)
    try:
        with open(RUTA_CONFIG, encoding="utf-8") as f:
            cfg.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
    except FileNotFoundError:
        pass
    except Exception as e:
        log.warning("Config inválida, uso valores por defecto: %r", e)
    # El instalador puede haber activado el inicio con Windows: reflejarlo
    cfg["iniciar_con_windows"] = inicio_windows_activo()
    return cfg


def guardar_config(cfg):
    with open(RUTA_CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def comando_inicio():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pythonw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pythonw}" "{os.path.abspath(__file__)}"'


def inicio_windows_activo():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_INICIO) as k:
            winreg.QueryValueEx(k, APP)
            return True
    except OSError:
        return False


def fijar_inicio_windows(activar):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_INICIO, 0, winreg.KEY_SET_VALUE) as k:
        if activar:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, comando_inicio())
        else:
            try:
                winreg.DeleteValue(k, APP)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------------------
# Simulador (misma lógica que la versión de Mac)
# ---------------------------------------------------------------------------
MODOS = {
    'foco':          {'duracion': (8, 30), 'pausa': (0.5, 2), 'salto': 0.35, 'shift': 0.25, 'ausencia': 0.01},
    'concentracion': {'duracion': (5, 20), 'pausa': (1, 2.5), 'salto': 0.25, 'shift': 0.20, 'ausencia': 0.02},
    'lectura':       {'duracion': (4, 12), 'pausa': (2, 5),   'salto': 0.10, 'shift': 0.05, 'ausencia': 0.04},
    'distraccion':   {'duracion': (3, 8),  'pausa': (3, 6),   'salto': 0.50, 'shift': 0.05, 'ausencia': 0.08},
    'descanso':      {'duracion': (1, 3),  'pausa': (5, 10),  'salto': 0.30, 'shift': 0.00, 'ausencia': 0.10},
}

TRANSICIONES = {
    'foco':          {'foco': 0.15, 'concentracion': 0.35, 'lectura': 0.25, 'distraccion': 0.20, 'descanso': 0.05},
    'concentracion': {'foco': 0.30, 'concentracion': 0.10, 'lectura': 0.30, 'distraccion': 0.25, 'descanso': 0.05},
    'lectura':       {'foco': 0.25, 'concentracion': 0.35, 'lectura': 0.05, 'distraccion': 0.25, 'descanso': 0.10},
    'distraccion':   {'foco': 0.20, 'concentracion': 0.30, 'lectura': 0.25, 'distraccion': 0.05, 'descanso': 0.20},
    'descanso':      {'foco': 0.40, 'concentracion': 0.40, 'lectura': 0.20},
}

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002


def siguiente_modo(actual):
    opciones = TRANSICIONES[actual]
    return random.choices(list(opciones), weights=list(opciones.values()))[0]


class Simulador:
    def __init__(self, obtener_cfg):
        self.obtener_cfg = obtener_cfg
        self.detener = threading.Event()
        self.hilo = None
        self.activo = False

    def iniciar(self):
        if self.hilo and self.hilo.is_alive():
            self.detener.set()
            self.hilo.join(timeout=3)
        self.detener.clear()
        self.activo = True
        self.hilo = threading.Thread(target=self._bucle, daemon=True)
        self.hilo.start()
        log.info("SIMULADOR EN MARCHA")

    def parar(self):
        self.activo = False
        self.detener.set()
        log.info("SIMULADOR DETENIDO")

    def _esperar(self, segundos):
        return self.detener.wait(segundos)

    def _bucle(self):
        # SetThreadExecutionState es por hilo: se activa y se limpia aquí mismo
        if self.obtener_cfg()["evitar_suspension"]:
            ctypes.windll.kernel32.SetThreadExecutionState(
                ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
        try:
            self._mover()
        finally:
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)

    def _mover(self):
        ancho, alto = pyautogui.size()
        c = self.obtener_cfg()
        proximo_tab = time.time() + random.uniform(c["pestana_min"], c["pestana_max"]) * 60
        energia = random.uniform(0.85, 1.15)
        modo = random.choice(['foco', 'concentracion', 'lectura'])
        fin_modo = time.time() + random.uniform(*MODOS[modo]['duracion']) * 60
        log.info("[Modo] %s (energía %.2f)", modo, energia)

        while not self.detener.is_set():
            try:
                c = self.obtener_cfg()
                m = max(0, min(int(c["margen"]), min(ancho, alto) // 3))

                if time.time() >= fin_modo:
                    modo = siguiente_modo(modo)
                    fin_modo = time.time() + random.uniform(*MODOS[modo]['duracion']) * 60
                    energia = min(1.4, max(0.7, energia + random.uniform(-0.1, 0.1)))
                    log.info("[Modo] %s (energía %.2f)", modo, energia)

                cfg = MODOS[modo]

                # 1. MOVIMIENTO: salto largo o ajuste corto cerca del cursor
                if random.random() < cfg['salto']:
                    dx = random.randint(m, ancho - m)
                    dy = random.randint(m, alto - m)
                    vel = random.uniform(0.4, 1.2)
                else:
                    x, y = pyautogui.position()
                    dx = min(ancho - m, max(m, x + random.randint(-250, 250)))
                    dy = min(alto - m, max(m, y + random.randint(-150, 150)))
                    vel = random.uniform(0.15, 0.6)
                pyautogui.moveTo(dx, dy, duration=vel, tween=pyautogui.easeInOutQuad)

                # 2. CAMBIAR DE PESTAÑA (Ctrl + Tab), intervalo irregular
                if c["cambiar_pestana"] and time.time() >= proximo_tab and modo != 'descanso':
                    pyautogui.hotkey('ctrl', 'tab')
                    log.info("[Acción] Cambio de pestaña enviado")
                    proximo_tab = time.time() + random.uniform(c["pestana_min"], c["pestana_max"]) * 60
                    if self._esperar(random.uniform(1, 2.5)):
                        break

                # 3. TECLA DISCRETA (Shift), a veces en ráfaga
                if c["usar_shift"] and random.random() < cfg['shift']:
                    for _ in range(random.choice([1, 1, 1, 2, 3])):
                        pyautogui.press('shift')
                        if self._esperar(random.uniform(0.1, 0.5)):
                            break

                # 4. PAUSA según el modo (+ a veces un rato largo quieto)
                pausa_max = float(c["pausa_maxima"])
                ritmo = float(c["ritmo"])
                if random.random() < cfg['ausencia']:
                    pausa = random.uniform(12, 30) * energia * ritmo
                    log.info("[Pausa] Quieto %.0fs", min(pausa, pausa_max))
                else:
                    pausa = random.uniform(*cfg['pausa']) * energia * ritmo
                if self._esperar(min(pausa, pausa_max)):
                    break

            except Exception as e:
                log.error("[Error] %r", e)
                if self._esperar(1):
                    break


# ---------------------------------------------------------------------------
# Interfaz: icono de bandeja + ventana de configuración
# ---------------------------------------------------------------------------
def imagen_icono(activo):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 62, 62), radius=14, fill=(32, 36, 44, 255))
    color = (46, 204, 113, 255) if activo else (231, 76, 60, 255)
    d.ellipse((16, 16, 48, 48), fill=color)
    return img


class App:
    def __init__(self):
        self.cfg = cargar_config()
        self.cola = queue.Queue()
        self.sim = Simulador(lambda: self.cfg)
        self.oyente = None
        self.ventana_cfg = None

        self.root = tk.Tk()
        self.root.withdraw()

        menu = pystray.Menu(
            pystray.MenuItem(lambda _: "Detener" if self.sim.activo else "Activar",
                             lambda: self.cola.put(self.alternar), default=True),
            pystray.MenuItem("Configuración…", lambda: self.cola.put(self.abrir_config)),
            pystray.MenuItem("Ver registro", lambda: os.startfile(RUTA_LOG)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Salir", lambda: self.cola.put(self.salir)),
        )
        self.icono = pystray.Icon(APP, imagen_icono(False), self._titulo(), menu)

    # --- estado ---------------------------------------------------------
    def _titulo(self):
        estado = "ACTIVO" if self.sim.activo else "detenido"
        return f"{APP}: {estado}  ({self.cfg['atajo']})"

    def alternar(self):
        if self.sim.activo:
            self.sim.parar()
        else:
            self.sim.iniciar()
        self.icono.icon = imagen_icono(self.sim.activo)
        self.icono.title = self._titulo()
        self.icono.update_menu()
        if self.cfg["notificaciones"]:
            try:
                self.icono.notify("🟢 En marcha" if self.sim.activo else "🔴 Detenido", APP)
            except Exception:
                pass

    # --- atajo global ---------------------------------------------------
    def iniciar_atajo(self):
        if self.oyente:
            self.oyente.stop()
            self.oyente = None
        try:
            self.oyente = keyboard.GlobalHotKeys({self.cfg["atajo"]: lambda: self.cola.put(self.alternar)})
            self.oyente.start()
            log.info("Atajo registrado: %s", self.cfg["atajo"])
        except Exception as e:
            log.error("Atajo inválido %r: %r", self.cfg["atajo"], e)
            messagebox.showerror(APP, f"El atajo '{self.cfg['atajo']}' no es válido.\n{e}")

    # --- bucle principal ------------------------------------------------
    def _procesar_cola(self):
        try:
            while True:
                self.cola.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(100, self._procesar_cola)

    def ejecutar(self):
        threading.Thread(target=self.icono.run, daemon=True).start()
        self.iniciar_atajo()
        if self.cfg["iniciar_activo"]:
            self.root.after(1500, self.alternar)
        self.root.after(100, self._procesar_cola)
        log.info("App iniciada")
        self.root.mainloop()

    def salir(self):
        self.sim.parar()
        if self.oyente:
            self.oyente.stop()
        self.icono.stop()
        self.root.quit()

    # --- ventana de configuración ---------------------------------------
    def abrir_config(self):
        if self.ventana_cfg and self.ventana_cfg.winfo_exists():
            self.ventana_cfg.deiconify()
            self.ventana_cfg.lift()
            self.ventana_cfg.focus_force()
            return

        w = tk.Toplevel(self.root)
        self.ventana_cfg = w
        w.title(f"{APP} – Configuración")
        w.resizable(False, False)
        w.attributes("-topmost", True)
        f = ttk.Frame(w, padding=16)
        f.grid()

        v = {
            "atajo": tk.StringVar(value=self.cfg["atajo"]),
            "ritmo": tk.DoubleVar(value=self.cfg["ritmo"]),
            "pausa_maxima": tk.IntVar(value=self.cfg["pausa_maxima"]),
            "margen": tk.IntVar(value=self.cfg["margen"]),
            "pestana_min": tk.IntVar(value=self.cfg["pestana_min"]),
            "pestana_max": tk.IntVar(value=self.cfg["pestana_max"]),
        }
        b = {k: tk.BooleanVar(value=self.cfg[k]) for k in (
            "cambiar_pestana", "usar_shift", "evitar_suspension",
            "iniciar_activo", "iniciar_con_windows", "notificaciones")}

        fila = 0

        def campo(texto, widget, ayuda=None):
            nonlocal fila
            ttk.Label(f, text=texto).grid(row=fila, column=0, sticky="w", pady=3)
            widget.grid(row=fila, column=1, sticky="we", pady=3, padx=(12, 0))
            if ayuda:
                ttk.Label(f, text=ayuda, foreground="#777").grid(row=fila, column=2, sticky="w", padx=8)
            fila += 1

        def seccion(texto):
            nonlocal fila
            ttk.Label(f, text=texto, font=("Segoe UI", 10, "bold")).grid(
                row=fila, column=0, columnspan=3, sticky="w", pady=(12 if fila else 0, 4))
            fila += 1

        seccion("General")
        campo("Atajo encender/apagar", ttk.Entry(f, textvariable=v["atajo"], width=22),
              "ej. <ctrl>+<alt>+p")
        for clave, texto in (("iniciar_activo", "Activar al abrir la app"),
                             ("iniciar_con_windows", "Abrir al iniciar Windows"),
                             ("notificaciones", "Mostrar notificaciones"),
                             ("evitar_suspension", "Evitar que se apague la pantalla")):
            ttk.Checkbutton(f, text=texto, variable=b[clave]).grid(row=fila, column=0, columnspan=3, sticky="w")
            fila += 1

        seccion("Comportamiento")
        campo("Ritmo (multiplica pausas)",
              ttk.Spinbox(f, from_=0.3, to=3.0, increment=0.1, textvariable=v["ritmo"], width=8),
              "1.0 normal · <1 más rápido")
        campo("Pausa máxima (s)",
              ttk.Spinbox(f, from_=2, to=600, textvariable=v["pausa_maxima"], width=8))
        campo("Margen de bordes (px)",
              ttk.Spinbox(f, from_=0, to=400, increment=10, textvariable=v["margen"], width=8))
        ttk.Checkbutton(f, text="Pulsar Shift de vez en cuando", variable=b["usar_shift"]).grid(
            row=fila, column=0, columnspan=3, sticky="w")
        fila += 1
        ttk.Checkbutton(f, text="Cambiar de pestaña (Ctrl+Tab)", variable=b["cambiar_pestana"]).grid(
            row=fila, column=0, columnspan=3, sticky="w")
        fila += 1
        campo("  cada (min) mínimo", ttk.Spinbox(f, from_=1, to=240, textvariable=v["pestana_min"], width=8))
        campo("  cada (min) máximo", ttk.Spinbox(f, from_=1, to=240, textvariable=v["pestana_max"], width=8))

        def restaurar():
            for k, var in v.items():
                var.set(DEFAULTS[k])
            for k, var in b.items():
                var.set(DEFAULTS[k])

        def guardar():
            try:
                nuevo = {k: var.get() for k, var in v.items()}
                nuevo.update({k: var.get() for k, var in b.items()})
                nuevo["atajo"] = nuevo["atajo"].strip().lower()
                keyboard.HotKey.parse(nuevo["atajo"])
                nuevo["ritmo"] = round(float(nuevo["ritmo"]), 2)
                if not (0.1 <= nuevo["ritmo"] <= 5):
                    raise ValueError("El ritmo debe estar entre 0.1 y 5.")
                if nuevo["pausa_maxima"] < 1:
                    raise ValueError("La pausa máxima debe ser al menos 1 s.")
                if not (1 <= nuevo["pestana_min"] <= nuevo["pestana_max"]):
                    raise ValueError("Los minutos de pestaña deben cumplir 1 ≤ mínimo ≤ máximo.")
            except (tk.TclError, ValueError) as e:
                messagebox.showerror(APP, f"Valor no válido:\n{e}", parent=w)
                return

            atajo_cambio = nuevo["atajo"] != self.cfg["atajo"]
            try:
                fijar_inicio_windows(nuevo["iniciar_con_windows"])
            except OSError as e:
                messagebox.showwarning(APP, f"No se pudo cambiar el inicio con Windows:\n{e}", parent=w)
            self.cfg = {**self.cfg, **nuevo}
            guardar_config(self.cfg)
            log.info("Configuración guardada")
            if atajo_cambio:
                self.iniciar_atajo()
            self.icono.title = self._titulo()
            w.destroy()

        botones = ttk.Frame(f)
        botones.grid(row=fila, column=0, columnspan=3, sticky="e", pady=(16, 0))
        ttk.Button(botones, text="Restaurar", command=restaurar).pack(side="left")
        ttk.Button(botones, text="Cancelar", command=w.destroy).pack(side="left", padx=6)
        ttk.Button(botones, text="Guardar", command=guardar).pack(side="left")
        w.bind("<Return>", lambda _: guardar())
        w.bind("<Escape>", lambda _: w.destroy())
        w.focus_force()


def ya_esta_abierta():
    """Evita dos instancias a la vez (mutex con nombre de Windows)."""
    ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\{APP}_instancia_unica")
    return ctypes.windll.kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS


if __name__ == "__main__":
    if ya_esta_abierta():
        ctypes.windll.user32.MessageBoxW(
            None, f"{APP} ya está abierto (mira el icono junto al reloj).", APP, 0x40)
        sys.exit(0)
    App().ejecutar()
