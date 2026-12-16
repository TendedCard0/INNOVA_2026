"""Deletreo: letras estables → palabra en curso → frase, con pausas en segundos."""

from __future__ import annotations

import unittest

from innova.ajustes import Ajustes
from innova.config import ETIQUETA_DETECTANDO, ETIQUETA_SIN_DETECCION
from innova.deletreo import MODO_LETRAS, MODO_PALABRAS, Deletreador, es_sena_visible
from innova import textos


class Reloj:
    """Reloj manual: cada fotograma avanza ``paso`` segundos."""

    def __init__(self, paso: float = 0.05) -> None:
        self.t = 100.0
        self.paso = paso

    def __call__(self) -> float:
        return self.t


def _alimentar(d: Deletreador, reloj: Reloj, etiqueta: str, segundos: float, **kw):
    eventos = []
    fin = reloj.t + segundos
    while reloj.t < fin - 1e-9:
        eventos.append(d.actualizar(etiqueta, **kw))
        reloj.t += reloj.paso
    return eventos


def _deletreador(reloj: Reloj, **kw) -> Deletreador:
    kw.setdefault("pausa_s", 1.0)
    kw.setdefault("min_letra_s", 0.2)
    return Deletreador(reloj=reloj, **kw)


class TestMarcadores(unittest.TestCase):
    def test_marcadores_no_son_senas(self) -> None:
        for marca in (ETIQUETA_DETECTANDO, ETIQUETA_SIN_DETECCION, "", None, "  ", "mano"):
            self.assertFalse(es_sena_visible(marca), marca)
        for sena in ("A", "LL", "Ñ", "hola"):
            self.assertTrue(es_sena_visible(sena), sena)


class TestLetras(unittest.TestCase):
    def test_letra_cuenta_una_vez_tras_el_tiempo_minimo(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        eventos = _alimentar(d, reloj, "H", 1.0)
        letras = [e.letra for e in eventos if e.letra]
        self.assertEqual(letras, ["H"])
        self.assertEqual(d.palabra_en_curso, "H")

    def test_letra_de_paso_no_entra(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        _alimentar(d, reloj, "H", 0.5)
        _alimentar(d, reloj, "N", 0.1)  # transición breve entre H y O
        _alimentar(d, reloj, "O", 0.5)
        self.assertEqual(d.palabra_en_curso, "HO")

    def test_palabra_se_cierra_tras_la_pausa(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        for letra in "HOLA":
            _alimentar(d, reloj, letra, 0.4)
        eventos = _alimentar(d, reloj, ETIQUETA_SIN_DETECCION, 0.9)
        self.assertFalse(any(e.palabra for e in eventos), "aún no pasa la pausa")
        eventos = _alimentar(d, reloj, ETIQUETA_SIN_DETECCION, 0.3)
        palabras = [e.palabra for e in eventos if e.palabra]
        self.assertEqual(palabras, ["HOLA"])
        self.assertEqual(d.palabra_en_curso, "")
        self.assertEqual(d.palabras, ["HOLA"])
        self.assertEqual(d.texto, "HOLA")

    def test_la_pausa_cuenta_en_segundos_no_en_fotogramas(self) -> None:
        # Cámara lenta (5 fps): la misma pausa en segundos cierra la palabra.
        reloj = Reloj(paso=0.2)
        d = _deletreador(reloj)
        _alimentar(d, reloj, "S", 0.6)
        _alimentar(d, reloj, "I", 0.6)
        eventos = _alimentar(d, reloj, ETIQUETA_DETECTANDO, 1.2)
        self.assertEqual([e.palabra for e in eventos if e.palabra], ["SI"])

    def test_letra_mantenida_no_cierra_la_palabra(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        eventos = _alimentar(d, reloj, "A", 5.0)
        self.assertFalse(any(e.palabra for e in eventos))
        self.assertEqual(d.palabra_en_curso, "A")

    def test_repetir_letra_requiere_soltarla(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        _alimentar(d, reloj, "O", 0.5)
        _alimentar(d, reloj, ETIQUETA_DETECTANDO, 0.2)
        _alimentar(d, reloj, "O", 0.5)
        self.assertEqual(d.palabra_en_curso, "OO")

    def test_dos_palabras_forman_frase(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        for palabra in ("HOLA", "ANA"):
            for letra in palabra:
                _alimentar(d, reloj, letra, 0.3)
                _alimentar(d, reloj, ETIQUETA_DETECTANDO, 0.1)
            _alimentar(d, reloj, ETIQUETA_SIN_DETECCION, 1.2)
        self.assertEqual(d.palabras, ["HOLA", "ANA"])
        self.assertEqual(d.texto, "HOLA ANA")

    def test_dinamica_cuenta_al_momento(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        evento = d.actualizar("J", dinamica=True)
        self.assertEqual(evento.letra, "J")
        self.assertEqual(d.palabra_en_curso, "J")

    def test_dinamica_repetida_no_se_suma_otra_vez(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        d.actualizar("Z", dinamica=True)
        _alimentar(d, reloj, ETIQUETA_DETECTANDO, 0.3)
        evento = d.actualizar("Z", dinamica=True, repetido=True)
        self.assertIsNone(evento.letra)
        self.assertEqual(d.palabra_en_curso, "Z")

    def test_letras_con_movimiento_y_quietas_se_mezclan(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        _alimentar(d, reloj, "A", 0.4)
        _alimentar(d, reloj, ETIQUETA_DETECTANDO, 0.1)
        d.actualizar("LL", dinamica=True)
        reloj.t += 0.05
        _alimentar(d, reloj, ETIQUETA_DETECTANDO, 0.1)
        _alimentar(d, reloj, "A", 0.4)
        self.assertEqual(d.palabra_en_curso, "ALLA")

    def test_limite_de_letras(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj, max_letras=3)
        for letra in "ABCDE":
            _alimentar(d, reloj, letra, 0.3)
        self.assertEqual(d.palabra_en_curso, "ABC")


class TestAcciones(unittest.TestCase):
    def test_borrar_quita_letra_y_luego_palabra(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        for letra in "SI":
            _alimentar(d, reloj, letra, 0.3)
        d.terminar_palabra()
        _alimentar(d, reloj, "N", 0.3)
        self.assertEqual(d.texto, "SI N")
        self.assertEqual(d.borrar_ultima(), "N")
        self.assertEqual(d.borrar_ultima(), "SI")
        self.assertIsNone(d.borrar_ultima())
        self.assertTrue(d.vacio)

    def test_terminar_palabra_sin_esperar(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        _alimentar(d, reloj, "Y", 0.3)
        self.assertEqual(d.terminar_palabra(), "Y")
        self.assertIsNone(d.terminar_palabra())
        self.assertEqual(d.palabras, ["Y"])

    def test_limpiar(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj)
        _alimentar(d, reloj, "A", 0.3)
        d.terminar_palabra()
        _alimentar(d, reloj, "B", 0.3)
        d.limpiar()
        self.assertTrue(d.vacio)
        self.assertEqual(d.texto, "")
        # Tras limpiar, la pausa no cierra una palabra vacía.
        eventos = _alimentar(d, reloj, ETIQUETA_SIN_DETECCION, 2.0)
        self.assertFalse(any(e.hay_cambio for e in eventos))

    def test_frase_guarda_las_ultimas_palabras(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj, max_palabras=2)
        for letra in "ABC":
            _alimentar(d, reloj, letra, 0.3)
            d.terminar_palabra()
        self.assertEqual(d.palabras, ["B", "C"])


class TestVocabulario(unittest.TestCase):
    def test_cada_sena_es_una_palabra(self) -> None:
        reloj = Reloj()
        d = _deletreador(reloj, modo=MODO_PALABRAS)
        eventos = _alimentar(d, reloj, "hola", 0.5)
        _alimentar(d, reloj, ETIQUETA_DETECTANDO, 0.2)
        eventos += _alimentar(d, reloj, "gracias", 0.5)
        self.assertEqual([e.palabra for e in eventos if e.palabra], ["hola", "gracias"])
        self.assertEqual(d.palabra_en_curso, "")
        self.assertEqual(d.texto, "hola gracias")
        self.assertIsNone(d.terminar_palabra())


class TestValidacion(unittest.TestCase):
    def test_parametros_invalidos(self) -> None:
        with self.assertRaises(ValueError):
            Deletreador(modo="otro")
        with self.assertRaises(ValueError):
            Deletreador(pausa_s=0)
        with self.assertRaises(ValueError):
            Deletreador(min_letra_s=-1)
        self.assertEqual(Deletreador().modo, MODO_LETRAS)


class TestAjustesYTextos(unittest.TestCase):
    def test_pausa_se_acota(self) -> None:
        self.assertEqual(Ajustes(pausa_palabra_s=0.1).normalizado().pausa_palabra_s, 0.6)
        self.assertEqual(Ajustes(pausa_palabra_s=9).normalizado().pausa_palabra_s, 4.0)

    def test_texto_frase(self) -> None:
        self.assertEqual(textos.texto_frase(["HOLA"], "AN", vocabulario=False), "HOLA AN▌")
        self.assertIn("Deletrea", textos.texto_frase([], "", vocabulario=False))
        self.assertIn("palabras", textos.texto_frase([], "", vocabulario=True))


if __name__ == "__main__":
    unittest.main()
