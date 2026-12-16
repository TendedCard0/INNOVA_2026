"""Voz: cola en otro hilo, motor mudo de respaldo y el guion de Windows."""

from __future__ import annotations

import base64
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from innova import voz as modulo_voz
from innova.ajustes import Ajustes, cargar_ajustes, guardar_ajustes, guardar_voz_activada
from innova.voz import (
    MotorComando,
    MotorNulo,
    MotorPowerShell,
    Voz,
    codificar_renglon,
    comando_powershell,
    crear_motor,
    preparar_texto,
)


class MotorFalso:
    nombre = "falso"

    def __init__(self, *, falla: bool = False, espera: threading.Event | None = None) -> None:
        self.dichas: list[str] = []
        self.iniciado = 0
        self.cerrado = False
        self.falla = falla
        self.espera = espera

    def iniciar(self) -> None:
        self.iniciado += 1

    def decir(self, texto: str) -> None:
        if self.espera is not None:
            self.espera.wait(2.0)
        if self.falla:
            raise OSError("sin audio")
        self.dichas.append(texto)

    def cerrar(self) -> None:
        self.cerrado = True


class TestPrepararTexto(unittest.TestCase):
    def test_limpia_y_pasa_mayusculas_a_minusculas(self) -> None:
        self.assertEqual(preparar_texto("  HOLA \n MAMÁ "), "hola mamá")
        self.assertEqual(preparar_texto("Buenos días"), "Buenos días")
        self.assertEqual(preparar_texto(""), "")
        self.assertEqual(preparar_texto(None), "")
        self.assertLessEqual(len(preparar_texto("a" * 1000)), modulo_voz.MAX_CARACTERES_FRASE)


class TestVozSinHilo(unittest.TestCase):
    def test_lee_lo_que_esta_en_la_cola(self) -> None:
        motor = MotorFalso()
        v = Voz(motor, hilo=False)
        self.assertTrue(v.decir("HOLA"))
        self.assertTrue(v.decir("Ana"))
        self.assertEqual(v.procesar_pendientes(), 2)
        self.assertEqual(motor.dichas, ["hola", "Ana"])

    def test_apagada_no_lee(self) -> None:
        motor = MotorFalso()
        v = Voz(motor, hilo=False, activa=False)
        self.assertFalse(v.decir("hola"))
        v.procesar_pendientes()
        self.assertEqual(motor.dichas, [])
        v.activa = True
        self.assertTrue(v.decir("hola"))
        v.procesar_pendientes()
        self.assertEqual(motor.dichas, ["hola"])

    def test_texto_vacio_no_entra(self) -> None:
        v = Voz(MotorFalso(), hilo=False)
        self.assertFalse(v.decir("   "))
        self.assertEqual(v.pendientes, 0)

    def test_descarta_las_frases_mas_viejas(self) -> None:
        motor = MotorFalso()
        v = Voz(motor, hilo=False, max_pendientes=2)
        for palabra in ("uno", "dos", "tres", "cuatro"):
            v.decir(palabra)
        v.procesar_pendientes()
        self.assertEqual(motor.dichas, ["tres", "cuatro"])

    def test_un_fallo_la_deja_muda(self) -> None:
        motor = MotorFalso(falla=True)
        v = Voz(motor, hilo=False)
        v.decir("hola")
        v.procesar_pendientes()
        self.assertFalse(v.disponible)
        self.assertFalse(v.decir("otra"))

    def test_preparar_inicia_el_motor(self) -> None:
        motor = MotorFalso()
        v = Voz(motor, hilo=False)
        v.preparar()
        self.assertEqual(v.procesar_pendientes(), 0)
        self.assertEqual(motor.iniciado, 1)

    def test_motor_nulo_no_hace_nada(self) -> None:
        v = Voz(MotorNulo())
        self.assertFalse(v.disponible)
        self.assertFalse(v.decir("hola"))
        v.cerrar()

    def test_cerrar_cierra_el_motor(self) -> None:
        motor = MotorFalso()
        v = Voz(motor, hilo=False)
        v.cerrar()
        self.assertTrue(motor.cerrado)
        self.assertFalse(v.decir("hola"))


class TestVozConHilo(unittest.TestCase):
    def test_decir_no_bloquea_al_llamador(self) -> None:
        puerta = threading.Event()
        motor = MotorFalso(espera=puerta)
        v = Voz(motor)
        try:
            inicio = time.monotonic()
            v.decir("hola")
            self.assertLess(time.monotonic() - inicio, 0.1)
            puerta.set()
            limite = time.monotonic() + 2.0
            while not motor.dichas and time.monotonic() < limite:
                time.sleep(0.01)
            self.assertEqual(motor.dichas, ["hola"])
        finally:
            v.cerrar()


class TestMotores(unittest.TestCase):
    def test_sin_programas_queda_el_motor_mudo(self) -> None:
        with patch.object(modulo_voz.shutil, "which", return_value=None):
            for plataforma in ("win32", "linux", "darwin"):
                self.assertIsInstance(crear_motor(plataforma), MotorNulo, plataforma)

    def test_windows_usa_powershell(self) -> None:
        with patch.object(modulo_voz.shutil, "which", return_value=r"C:\\Windows\\powershell.exe"):
            self.assertIsInstance(crear_motor("win32"), MotorPowerShell)

    def test_linux_usa_espeak(self) -> None:
        def which(nombre: str) -> str | None:
            return "/usr/bin/espeak-ng" if nombre == "espeak-ng" else None

        with patch.object(modulo_voz.shutil, "which", side_effect=which):
            motor = crear_motor("linux")
        self.assertIsInstance(motor, MotorComando)
        self.assertEqual(motor.nombre, "espeak-ng")

    def test_guion_de_windows_busca_voz_en_espanol(self) -> None:
        comando = comando_powershell("powershell")
        self.assertEqual(comando[0], "powershell")
        self.assertIn("-EncodedCommand", comando)
        guion = base64.b64decode(comando[-1]).decode("utf-16-le")
        self.assertIn("System.Speech", guion)
        self.assertIn("es-MX", guion)

    def test_renglon_en_base64_conserva_acentos(self) -> None:
        renglon = codificar_renglon("mamá y ñandú")
        self.assertTrue(renglon.endswith(b"\n"))
        self.assertEqual(base64.b64decode(renglon.strip()).decode("utf-8"), "mamá y ñandú")


@unittest.skipIf(sys.platform == "win32", "usa un guion de shell como PowerShell falso")
class TestProcesos(unittest.TestCase):
    def test_powershell_falso_recibe_un_renglon_por_frase(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            salida = Path(tmp) / "renglones.txt"
            falso = Path(tmp) / "powershell"
            falso.write_text(f"#!/bin/sh\ncat > '{salida}'\n", encoding="utf-8")
            falso.chmod(falso.stat().st_mode | stat.S_IEXEC)
            motor = MotorPowerShell(str(falso))
            motor.decir("hola")
            motor.decir("mamá")
            motor.cerrar()
            renglones = salida.read_bytes().splitlines()
            textos_leidos = [base64.b64decode(r).decode("utf-8") for r in renglones]
            self.assertEqual(textos_leidos, ["hola", "mamá"])

    def test_powershell_cerrado_levanta_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            falso = Path(tmp) / "powershell"
            falso.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            falso.chmod(falso.stat().st_mode | stat.S_IEXEC)
            motor = MotorPowerShell(str(falso))
            motor.iniciar()
            assert motor._proceso is not None
            motor._proceso.wait(timeout=5)
            with self.assertRaises(OSError):
                motor.decir("hola")
            motor.cerrar()

    def test_comando_por_frase(self) -> None:
        if not os.path.exists("/bin/true") or not os.path.exists("/bin/false"):
            self.skipTest("sin /bin/true")
        MotorComando(["/bin/true"], "true").decir("hola")
        with self.assertRaises(OSError):
            MotorComando(["/bin/false"], "false").decir("hola")


class TestAjustesVoz(unittest.TestCase):
    def test_guardar_voz_no_pisa_otros_ajustes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "config.json"
            guardar_ajustes(Ajustes(umbral_confianza=0.7, tema="oscuro"), ruta)
            guardar_voz_activada(False, ruta)
            aj = cargar_ajustes(ruta)
            self.assertFalse(aj.voz_activada)
            self.assertAlmostEqual(aj.umbral_confianza, 0.7)
            self.assertEqual(aj.tema, "oscuro")

    def test_json_sin_clave_deja_la_voz_encendida(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "config.json"
            ruta.write_text(json.dumps({"tema": "claro"}), encoding="utf-8")
            self.assertTrue(cargar_ajustes(ruta).voz_activada)

    def test_valores_raros_en_el_json(self) -> None:
        self.assertFalse(Ajustes(voz_activada="no").normalizado().voz_activada)
        self.assertTrue(Ajustes(voz_activada="sí").normalizado().voz_activada)
        self.assertTrue(Ajustes(voz_activada=None).normalizado().voz_activada)


if __name__ == "__main__":
    unittest.main()
