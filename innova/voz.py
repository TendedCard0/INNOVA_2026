"""Lectura en voz alta, sin internet y sin dependencias nuevas.

* **Windows:** las voces del propio sistema (SAPI) a través de
  ``System.Speech``. Se abre un solo proceso de Windows PowerShell que se queda
  esperando frases; así la primera palabra tarda un poco y las demás salen al
  momento. Si el equipo tiene una voz en español (México de preferencia), se usa.
* **Linux:** ``espeak-ng`` o ``espeak`` si están instalados.
* **macOS:** ``say``.
* **Cualquier otro caso:** un motor mudo que no hace nada.

La voz corre en su propio hilo: ``Voz.decir`` solo deja la frase en una cola y
regresa, así la pantalla de la cámara nunca se congela esperando al audio. Si
el motor falla una vez, la voz se calla sola en vez de tumbar la app.
"""

from __future__ import annotations

import base64
import queue
import shutil
import subprocess
import sys
import threading
from typing import Protocol

from innova.config import MAX_FRASES_PENDIENTES_VOZ

MAX_CARACTERES_FRASE = 200
_SIN_VENTANA = 0x08000000  # subprocess.CREATE_NO_WINDOW en Windows


class MotorVoz(Protocol):
    """Contrato mínimo de un motor de texto a voz."""

    nombre: str

    def iniciar(self) -> None: ...

    def decir(self, texto: str) -> None: ...

    def cerrar(self) -> None: ...


class MotorNulo:
    """No suena. Se usa cuando el equipo no tiene ninguna voz utilizable."""

    nombre = "ninguno"

    def iniciar(self) -> None:
        return

    def decir(self, texto: str) -> None:
        del texto

    def cerrar(self) -> None:
        return


def preparar_texto(texto: str | None) -> str:
    """Una sola línea, sin espacios sobrantes y de largo acotado.

    Las palabras deletreadas llegan en mayúsculas («HOLA»). Muchas voces leen
    eso letra por letra como una sigla, así que se pasan a minúsculas.
    """
    limpio = " ".join((texto or "").split())
    if not limpio:
        return ""
    limpio = limpio[:MAX_CARACTERES_FRASE]
    if limpio.isupper():
        limpio = limpio.lower()
    return limpio


# -- Windows: System.Speech en un proceso de PowerShell -----------------------

# Cada renglón que llega por stdin es UTF-8 en base64: así las tildes y la ñ no
# dependen de la página de códigos de la consola.
GUION_POWERSHELL = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voces = @($s.GetInstalledVoices() | Where-Object { $_.Enabled })
$v = $voces | Where-Object { $_.VoiceInfo.Culture.Name -like 'es-MX*' } | Select-Object -First 1
if (-not $v) { $v = $voces | Where-Object { $_.VoiceInfo.Culture.Name -like 'es*' } | Select-Object -First 1 }
if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }
$s.SetOutputToDefaultAudioDevice()
while ($true) {
    $l = [Console]::In.ReadLine()
    if ($null -eq $l) { break }
    $l = $l.Trim()
    if (-not $l) { continue }
    try {
        $t = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String($l))
        if ($t) { $s.Speak($t) }
    } catch { }
}
$s.Dispose()
"""


def comando_powershell(ejecutable: str = "powershell") -> list[str]:
    codificado = base64.b64encode(GUION_POWERSHELL.encode("utf-16-le")).decode("ascii")
    return [
        ejecutable,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-EncodedCommand",
        codificado,
    ]


def codificar_renglon(texto: str) -> bytes:
    return base64.b64encode(texto.encode("utf-8")) + b"\n"


class MotorPowerShell:
    """SAPI de Windows. Un proceso que vive mientras la app esté abierta."""

    nombre = "windows"

    def __init__(self, ejecutable: str = "powershell") -> None:
        self._ejecutable = ejecutable
        self._proceso: subprocess.Popen | None = None

    def iniciar(self) -> None:
        # Se abre una sola vez. Si el proceso muere, ``decir`` avisa con OSError
        # y la Voz se calla, en vez de abrir PowerShell otra vez por cada palabra.
        if self._proceso is not None:
            return
        banderas = _SIN_VENTANA if sys.platform == "win32" else 0
        self._proceso = subprocess.Popen(
            comando_powershell(self._ejecutable),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=banderas,
        )

    def decir(self, texto: str) -> None:
        self.iniciar()
        proceso = self._proceso
        if proceso is None or proceso.stdin is None:
            raise OSError("No se pudo abrir la voz de Windows.")
        if proceso.poll() is not None:
            raise OSError("La voz de Windows se cerró.")
        proceso.stdin.write(codificar_renglon(texto))
        proceso.stdin.flush()

    def cerrar(self) -> None:
        proceso = self._proceso
        self._proceso = None
        if proceso is None:
            return
        try:
            if proceso.stdin is not None:
                proceso.stdin.close()
            proceso.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            try:
                proceso.kill()
            except OSError:
                pass


# -- Linux y macOS: un programa por frase ------------------------------------


class MotorComando:
    """``espeak-ng``, ``espeak`` o ``say``: se llama una vez por frase."""

    def __init__(self, comando: list[str], nombre: str) -> None:
        self._comando = list(comando)
        self.nombre = nombre

    def iniciar(self) -> None:
        return

    def decir(self, texto: str) -> None:
        resultado = subprocess.run(
            [*self._comando, texto],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
        if resultado.returncode != 0:
            raise OSError(f"{self.nombre} terminó con código {resultado.returncode}.")

    def cerrar(self) -> None:
        return


def crear_motor(plataforma: str | None = None) -> MotorVoz:
    """El mejor motor disponible en este equipo, o uno mudo."""
    sistema = plataforma or sys.platform
    if sistema == "win32":
        ejecutable = shutil.which("powershell") or shutil.which("powershell.exe")
        if ejecutable:
            return MotorPowerShell(ejecutable)
        return MotorNulo()
    if sistema == "darwin":
        if shutil.which("say"):
            return MotorComando(["say"], "say")
        return MotorNulo()
    for programa, voz in (("espeak-ng", "es-419"), ("espeak", "es")):
        if shutil.which(programa):
            return MotorComando([programa, "-v", voz], programa)
    return MotorNulo()


# -- Fachada para las pantallas ----------------------------------------------

_INICIAR = object()
_SALIR = object()


class Voz:
    """Cola de frases y un hilo que las pasa al motor sin bloquear la UI."""

    def __init__(
        self,
        motor: MotorVoz | None = None,
        *,
        activa: bool = True,
        hilo: bool = True,
        max_pendientes: int = MAX_FRASES_PENDIENTES_VOZ,
    ) -> None:
        self.motor: MotorVoz = motor if motor is not None else crear_motor()
        self.activa = bool(activa)
        self._roto = isinstance(self.motor, MotorNulo)
        self._max = max(1, int(max_pendientes))
        self._cola: queue.Queue[object] = queue.Queue()
        self._cerrada = False
        self._hilo: threading.Thread | None = None
        if hilo and not self._roto:
            self._hilo = threading.Thread(target=self._bucle, name="voz-mamatlatolli", daemon=True)
            self._hilo.start()

    @property
    def disponible(self) -> bool:
        """True si este equipo tiene una voz que funciona."""
        return not self._roto and not self._cerrada

    @property
    def pendientes(self) -> int:
        return self._cola.qsize()

    def preparar(self) -> None:
        """Abre el motor en segundo plano para que la primera palabra no tarde."""
        if self.disponible:
            self._cola.put(_INICIAR)

    def decir(self, texto: str | None) -> bool:
        """Deja la frase en la cola. True si se va a leer."""
        if not self.activa or not self.disponible:
            return False
        limpio = preparar_texto(texto)
        if not limpio:
            return False
        self._descartar_viejas()
        self._cola.put(limpio)
        return True

    def procesar_pendientes(self) -> int:
        """Lee todo lo que hay en la cola en este hilo. Para pruebas sin hilo."""
        leidas = 0
        while True:
            try:
                elemento = self._cola.get_nowait()
            except queue.Empty:
                return leidas
            if elemento is _SALIR:
                return leidas
            if self._atender(elemento):
                leidas += 1

    def cerrar(self) -> None:
        if self._cerrada:
            return
        self._cerrada = True
        self._vaciar()
        hilo = self._hilo
        if hilo is not None and hilo.is_alive() and threading.current_thread() is not hilo:
            self._cola.put(_SALIR)
            hilo.join(timeout=1.0)
        try:
            self.motor.cerrar()
        except Exception:  # noqa: BLE001 — cerrar nunca debe tumbar la salida de la app
            pass

    # -- Interno ---------------------------------------------------------------

    def _bucle(self) -> None:
        while True:
            elemento = self._cola.get()
            if elemento is _SALIR:
                return
            self._atender(elemento)

    def _atender(self, elemento: object) -> bool:
        if self._roto or self._cerrada:
            return False
        try:
            if elemento is _INICIAR:
                self.motor.iniciar()
                return False
            if not self.activa or not isinstance(elemento, str):
                return False
            self.motor.decir(elemento)
            return True
        except Exception:  # noqa: BLE001 — sin voz es mejor que una app caída
            self._roto = True
            self._vaciar()
            return False

    def _descartar_viejas(self) -> None:
        while self._cola.qsize() >= self._max:
            try:
                self._cola.get_nowait()
            except queue.Empty:
                return

    def _vaciar(self) -> None:
        while True:
            try:
                self._cola.get_nowait()
            except queue.Empty:
                return
