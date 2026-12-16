"""Deletreo: junta las señas reconocidas en palabras y una frase.

En **Abecedario** (``MODO_LETRAS``) cada letra estable se suma a la palabra en
curso. Cuando pasan ``pausa_s`` segundos sin ninguna letra en pantalla (la mano
baja o sale de cuadro), la palabra se cierra y pasa a la frase.

En **Vocabulario** (``MODO_PALABRAS``) cada seña ya es una palabra: se suma
directo a la frase.

Reglas para no sumar de más:

* Una letra quieta cuenta cuando lleva ``min_letra_s`` visible. Así no entran
  las letras de paso que el filtro llega a mostrar mientras la mano cambia.
* Una seña con movimiento (``dinamica=True``) cuenta al momento, porque el
  reconocedor la muestra un solo fotograma.
* La misma letra mantenida cuenta una sola vez. Para repetirla hay que soltarla
  (que la pantalla pase por «—» o «Buscando…») o hacer otra letra en medio.

Todo usa segundos de un reloj monótono, no fotogramas, para que funcione igual
con cámaras lentas o rápidas. ``ahora`` se puede pasar a mano en las pruebas.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from innova.config import (
    ETIQUETA_DETECTANDO,
    ETIQUETA_SIN_DETECCION,
    MAX_LETRAS_PALABRA,
    MAX_PALABRAS_FRASE,
    MIN_LETRA_S,
    PAUSA_PALABRA_S,
)

MODO_LETRAS = "letras"
MODO_PALABRAS = "palabras"

_MARCADORES = {
    "",
    "-",
    ETIQUETA_SIN_DETECCION,
    ETIQUETA_DETECTANDO,
    "detectando...",
    "detectando",
    "mano",
}


@dataclass
class EventoDeletreo:
    """Lo que cambió en este fotograma. Ambos campos en None: nada nuevo."""

    letra: str | None = None
    palabra: str | None = None

    @property
    def hay_cambio(self) -> bool:
        return self.letra is not None or self.palabra is not None


def es_sena_visible(etiqueta: str | None) -> bool:
    """False para los marcadores de espera del reconocedor."""
    texto = (etiqueta or "").strip()
    return texto.lower() not in _MARCADORES


class Deletreador:
    """Acumula señas estables en una palabra en curso y una frase."""

    def __init__(
        self,
        *,
        modo: str = MODO_LETRAS,
        pausa_s: float = PAUSA_PALABRA_S,
        min_letra_s: float = MIN_LETRA_S,
        max_palabras: int = MAX_PALABRAS_FRASE,
        max_letras: int = MAX_LETRAS_PALABRA,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        if modo not in {MODO_LETRAS, MODO_PALABRAS}:
            raise ValueError(f"Modo de deletreo desconocido: {modo!r}")
        if pausa_s <= 0:
            raise ValueError("pausa_s debe ser mayor que 0.")
        if min_letra_s < 0:
            raise ValueError("min_letra_s no puede ser negativo.")
        if max_palabras < 1 or max_letras < 1:
            raise ValueError("max_palabras y max_letras deben ser >= 1.")
        self.modo = modo
        self.pausa_s = float(pausa_s)
        self.min_letra_s = float(min_letra_s)
        self.max_palabras = int(max_palabras)
        self.max_letras = int(max_letras)
        self._reloj = reloj

        self._letras: list[str] = []
        self._palabras: list[str] = []
        self._vigente: str | None = None
        self._t_inicio = 0.0
        self._sumada = False
        self._t_ultima_vista: float | None = None

    # -- Lectura -------------------------------------------------------------

    @property
    def palabra_en_curso(self) -> str:
        return "".join(self._letras)

    @property
    def palabras(self) -> list[str]:
        return list(self._palabras)

    @property
    def texto(self) -> str:
        """Frase completa, con la palabra en curso al final si la hay."""
        partes = list(self._palabras)
        if self._letras:
            partes.append(self.palabra_en_curso)
        return " ".join(partes)

    @property
    def vacio(self) -> bool:
        return not self._letras and not self._palabras

    # -- Fotograma a fotograma ----------------------------------------------

    def actualizar(
        self,
        etiqueta: str | None,
        *,
        dinamica: bool = False,
        repetido: bool = False,
        ahora: float | None = None,
    ) -> EventoDeletreo:
        """Incorpora la seña que la pantalla muestra en este fotograma."""
        t = self._reloj() if ahora is None else float(ahora)
        evento = EventoDeletreo()
        sena = (etiqueta or "").strip()

        if not es_sena_visible(sena):
            self._vigente = None
            self._sumada = False
            if (
                self.modo == MODO_LETRAS
                and self._letras
                and self._t_ultima_vista is not None
                and t - self._t_ultima_vista >= self.pausa_s
            ):
                evento.palabra = self._cerrar_palabra()
            return evento

        self._t_ultima_vista = t
        if repetido:
            # La seña ya se sumó cuando se reconoció. Solo se mantiene en pantalla.
            self._vigente = sena
            self._sumada = True
            return evento

        if sena != self._vigente:
            self._vigente = sena
            self._t_inicio = t
            self._sumada = False

        if self._sumada:
            return evento
        if dinamica or t - self._t_inicio >= self.min_letra_s:
            self._sumada = True
            if self.modo == MODO_PALABRAS:
                self._agregar_palabra(sena)
                evento.palabra = sena
            elif len(self._letras) < self.max_letras:
                self._letras.append(sena)
                evento.letra = sena
        return evento

    # -- Acciones del usuario -------------------------------------------------

    def terminar_palabra(self) -> str | None:
        """Cierra la palabra en curso ahora mismo (botón o Enter)."""
        if not self._letras:
            return None
        return self._cerrar_palabra()

    def borrar_ultima(self) -> str | None:
        """Quita la última letra; si no hay palabra en curso, la última palabra.

        Devuelve lo que se borró, o None si no había nada.
        """
        if self._letras:
            return self._letras.pop()
        if self._palabras:
            return self._palabras.pop()
        return None

    def limpiar(self) -> None:
        self._letras.clear()
        self._palabras.clear()
        self._vigente = None
        self._sumada = False
        self._t_ultima_vista = None

    # -- Interno ---------------------------------------------------------------

    def _cerrar_palabra(self) -> str:
        palabra = self.palabra_en_curso
        self._letras.clear()
        self._agregar_palabra(palabra)
        return palabra

    def _agregar_palabra(self, palabra: str) -> None:
        self._palabras.append(palabra)
        if len(self._palabras) > self.max_palabras:
            self._palabras = self._palabras[-self.max_palabras :]
