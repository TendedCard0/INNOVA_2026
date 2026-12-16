"""Constantes y textos visibles de Mamatlatolli (español de México)."""

from __future__ import annotations

from innova.rutas import ruta_ajustes, ruta_plantillas
from innova.textos import MENSAJE_CAMARA_AUSENTE
from innova.tema import (  # noqa: F401 — reexportados para overlay y código existente
    BGR_CAJA,
    BGR_CONEXION,
    BGR_LANDMARK,
    BGR_SOMBRA,
    BGR_TEXTO,
    COLOR_ACENTO,
    COLOR_ACENTO_HOVER,
    COLOR_ACENTO_SUAVE,
    COLOR_AVISO,
    COLOR_ERROR,
    COLOR_FONDO,
    COLOR_PANEL,
    COLOR_TEXTO,
    COLOR_TEXTO_MUDO,
)

# El paquete Python se llama `innova` (carpeta del repositorio), pero el
# nombre del software es Mamatlatolli.
NOMBRE_PRODUCTO = "Mamatlatolli"
TITULO_VENTANA = "Mamatlatolli"
SUBTITULO = "Lengua de Señas Mexicana · Abecedario y Vocabulario"

ANCHO_VIDEO = 640
ALTO_VIDEO = 480
FPS_OBJETIVO = 30
MAX_MANOS = 2
MAX_LINEAS_TRANSCRIPCION = 10
INTERVALO_TRANSCRIPCION_S = 2.0

# Confianza mínima de MediaPipe para reportar una mano.
CONFIANZA_DETECCION = 0.6
CONFIANZA_SEGUIMIENTO = 0.5

ETIQUETA_SIN_DETECCION = "—"
ETIQUETA_DETECTANDO = "detectando…"

# Reconocimiento (fase 2a estática + 2b DTW).
VERSION_ESQUEMA = "1.0"
# En desarrollo apuntan a datos/ del repositorio. Empaquetado, a la carpeta
# escribible del usuario (en Windows, %LOCALAPPDATA%\Mamatlatolli).
# Ver innova/rutas.py y docs/empaquetado.md.
RUTA_PLANTILLAS = ruta_plantillas()
RUTA_AJUSTES = ruta_ajustes()
METRICA_DISTANCIA = "euclidiana"  # "euclidiana" | "coseno"
# Distancia RMS a partir de la cual la confianza cae a 0.
SATURACION_DISTANCIA = 0.55
SATURACION_DTW = 0.50
UMBRAL_CONFIANZA_LETRA = 0.60
# Histéresis: umbral más bajo para *mantener* la letra ya comprometida.
UMBRAL_HISTERSIS = 0.40
FOTOGRAMAS_CONSECUTIVOS = 6
VOTOS_M = 5
VENTANA_K = 8
FOTOGRAMAS_PACIENCIA = 12

# Enrutado automático estático vs dinámico (ventana ~0.4–0.8 s).
VENTANA_MOVIMIENTO_S = 0.60
UMBRAL_MOVIMIENTO = 0.08
SENSIBILIDAD_MOVIMIENTO = 0.50
MAX_DURACION_DINAMICA_S = 1.80
MIN_FOTOGRAMAS_DINAMICO = 6
FOTOGRAMAS_REPOSO_DINAMICO = 5
COOLDOWN_DINAMICO_S = 0.45

# Deletreo (Abecedario): letras estables → palabra → frase.
# Una letra se suma cuando lleva MIN_LETRA_S visible (las de movimiento, al
# momento). La palabra termina tras PAUSA_PALABRA_S sin ninguna letra en pantalla.
PAUSA_PALABRA_S = 1.5
MIN_LETRA_S = 0.25
MAX_PALABRAS_FRASE = 12
MAX_LETRAS_PALABRA = 24

# Lectura en voz alta (sin internet). Si se acumulan frases, se descartan las
# más viejas para que la voz no se quede atrás de la conversación.
MAX_FRASES_PENDIENTES_VOZ = 4

# Los colores (hex y BGR) se definen en innova.tema y se reexportan arriba.
# aplicar_tema() actualiza estos nombres para quien lea innova.config en vivo.

# Pares de landmarks al estilo MediaPipe Hands (21 puntos).
CONEXIONES_MANO: tuple[tuple[int, int], ...] = (
    (0, 1),
    (1, 2),
    (2, 3),
    (3, 4),  # pulgar
    (0, 5),
    (5, 6),
    (6, 7),
    (7, 8),  # índice
    (0, 9),
    (9, 10),
    (10, 11),
    (11, 12),  # medio
    (0, 13),
    (13, 14),
    (14, 15),
    (15, 16),  # anular
    (0, 17),
    (17, 18),
    (18, 19),
    (19, 20),  # meñique
    (5, 9),
    (9, 13),
    (13, 17),  # palma
)
