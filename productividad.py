import threading
import pyautogui
import time
import random
import sys
import os
import subprocess
from pynput import keyboard

#python3 productividad.py

# Mantenemos desactivado el freno por si acaso, aunque ya protegimos los bordes
pyautogui.FAILSAFE = False

# Estado del simulador
activo = False
hilo_movimiento = None
detener = threading.Event()
caffeinate = None

# Ninguna pausa supera esto (segundos), para que no se apague la pantalla
PAUSA_MAXIMA = 15

print("==================================================")
print("     SISTEMA MULTIACCIÓN MEJORADO (CON SCROLL)    ")
print("==================================================")
print("-> PRESIONA:  Ctrl + Cmd + P  para ENCENDER/APAGAR.")
print("-> Revisa esta terminal para ver el estado.")
print("==================================================")

# MODOS DE "ÁNIMO": cada uno tiene su propio ritmo
#   duracion:    cuánto dura el modo (minutos, min-max)
#   pausa:       espera entre acciones (segundos, min-max)
#   salto:       probabilidad de moverse lejos (vs. un ajuste corto cerca del cursor)
#   shift:       probabilidad de tecla shift en cada acción
#   ausencia:    probabilidad de quedarse quieto un buen rato (pensar, leer, celular)
MODOS = {
    'foco':          {'duracion': (8, 30), 'pausa': (0.5, 2),   'salto': 0.35, 'shift': 0.25, 'ausencia': 0.01},
    'concentracion': {'duracion': (5, 20), 'pausa': (1, 2.5),   'salto': 0.25, 'shift': 0.20, 'ausencia': 0.02},
    'lectura':       {'duracion': (4, 12), 'pausa': (2, 5),     'salto': 0.10, 'shift': 0.05, 'ausencia': 0.04},
    'distraccion':   {'duracion': (3, 8),  'pausa': (3, 6),     'salto': 0.50, 'shift': 0.05, 'ausencia': 0.08},
    'descanso':      {'duracion': (1, 3),  'pausa': (5, 10),    'salto': 0.30, 'shift': 0.00, 'ausencia': 0.10},
}

# Probabilidad de pasar de un modo a otro (como se encadenan en una persona real)
TRANSICIONES = {
    'foco':          {'foco': 0.15, 'concentracion': 0.35, 'lectura': 0.25, 'distraccion': 0.20, 'descanso': 0.05},
    'concentracion': {'foco': 0.30, 'concentracion': 0.10, 'lectura': 0.30, 'distraccion': 0.25, 'descanso': 0.05},
    'lectura':       {'foco': 0.25, 'concentracion': 0.35, 'lectura': 0.05, 'distraccion': 0.25, 'descanso': 0.10},
    'distraccion':   {'foco': 0.20, 'concentracion': 0.30, 'lectura': 0.25, 'distraccion': 0.05, 'descanso': 0.20},
    'descanso':      {'foco': 0.40, 'concentracion': 0.40, 'lectura': 0.20},
}


def esperar(segundos):
    """Sleep interrumpible: devuelve True si hay que detenerse."""
    return detener.wait(segundos)


def siguiente_modo(actual):
    opciones = TRANSICIONES[actual]
    return random.choices(list(opciones), weights=list(opciones.values()))[0]


def bucle_movimiento():
    ancho, alto = pyautogui.size()

    # El cambio de pestaña ya no es cada 10 min exactos: varía entre 6 y 16 min
    proximo_tab = time.time() + random.uniform(6, 16) * 60

    # Energía general: deriva lentamente con las horas y escala todas las pausas
    energia = random.uniform(0.85, 1.15)

    modo = random.choice(['foco', 'concentracion', 'lectura'])
    fin_modo = time.time() + random.uniform(*MODOS[modo]['duracion']) * 60
    print(f"[Modo] {modo} (energía {energia:.2f})")

    while not detener.is_set():
        try:
            if time.time() >= fin_modo:
                modo = siguiente_modo(modo)
                fin_modo = time.time() + random.uniform(*MODOS[modo]['duracion']) * 60
                energia = min(1.4, max(0.7, energia + random.uniform(-0.1, 0.1)))
                print(f"[Modo] {modo} (energía {energia:.2f})")

            cfg = MODOS[modo]

            # 1. MOVIMIENTO: a veces salto largo, a veces ajuste corto cerca del cursor
            if random.random() < cfg['salto']:
                destino_x = random.randint(100, ancho - 100)
                destino_y = random.randint(100, alto - 100)
                velocidad = random.uniform(0.4, 1.2)
            else:
                x, y = pyautogui.position()
                destino_x = min(ancho - 100, max(100, x + random.randint(-250, 250)))
                destino_y = min(alto - 100, max(100, y + random.randint(-150, 150)))
                velocidad = random.uniform(0.15, 0.6)
            pyautogui.moveTo(destino_x, destino_y, duration=velocidad, tween=pyautogui.easeInOutQuad)

            # 2. CAMBIAR DE PESTAÑA EN SAFARI (Ctrl + Tab), intervalo irregular
            if time.time() >= proximo_tab and modo != 'descanso':
                pyautogui.hotkey('ctrl', 'tab')
                print("[Acción] Safari: Cambio de pestaña enviado.")
                proximo_tab = time.time() + random.uniform(6, 16) * 60
                if esperar(random.uniform(1, 2.5)):
                    break

            # 3. TECLA DISCRETA (Shift), a veces en ráfaga como si escribieras
            if random.random() < cfg['shift']:
                for _ in range(random.choice([1, 1, 1, 2, 3])):
                    pyautogui.press('shift')
                    if esperar(random.uniform(0.1, 0.5)):
                        break

            # 4. PAUSA según el modo (+ de vez en cuando un rato largo sin tocar nada)
            if random.random() < cfg['ausencia']:
                pausa = random.uniform(12, 30) * energia
                print(f"[Pausa] Quieto {min(pausa, PAUSA_MAXIMA):.0f}s")
            else:
                pausa = random.uniform(*cfg['pausa']) * energia
            if esperar(min(pausa, PAUSA_MAXIMA)):
                break

        except Exception as e:
            # Mostrar el error y esperar un poco, para no quedar girando en vacío
            print(f"[Error] {e!r}")
            if esperar(1):
                break


def alternar_estado():
    global activo, hilo_movimiento, caffeinate
    if activo:
        activo = False
        detener.set()
        if caffeinate:
            caffeinate.terminate()
            caffeinate = None
        print("\n🔴 [ESTADO] SIMULADOR DETENIDO.")
    else:
        if hilo_movimiento and hilo_movimiento.is_alive():
            hilo_movimiento.join(timeout=3)
        activo = True
        detener.clear()
        # Evita que la pantalla y el Mac se duerman mientras está activo
        # (-w: se cierra solo si este script muere)
        caffeinate = subprocess.Popen(['caffeinate', '-di', '-w', str(os.getpid())])
        print("\n🟢 [ESTADO] SIMULADOR EN MARCHA (Mouse libre + Scroll + Tabs)...")
        hilo_movimiento = threading.Thread(target=bucle_movimiento, daemon=True)
        hilo_movimiento.start()

# Configurar el atajo de teclado global
with keyboard.GlobalHotKeys({'<ctrl>+<cmd>+p': alternar_estado}) as listener:
    try:
        listener.join()
    except KeyboardInterrupt:
        print("\nScript cerrado correctamente.")
        sys.exit()
