"""Feste D9-Kamerageometrie für den IMX219; keine auswählbaren Profile."""

VIDEO_SIZE = (1640, 1232)
LORES_SIZE = (320, 240)
LUMA_SHAPE = (LORES_SIZE[1], LORES_SIZE[0])
# Native Koordinaten der auf der Zielhardware gemessenen aktiven Sensorfläche.
SENSOR_CROP = (8, 8, 3280, 2464)
VIDEO_FPS = 25
FRAME_DURATION_US = 1_000_000 // VIDEO_FPS
