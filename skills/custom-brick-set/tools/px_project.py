"""Pixel position of a camera-space point (pure maths, so it can be tested without Blender)."""
import math


def project_px(p: tuple, angle: float, shift: tuple, width: int, height: int) -> tuple:
    """p = (x, y, z) in camera space (looking down -z, y up); angle = horizontal FOV in radians;
    shift = Blender's camera shift_x/shift_y (fractions of the image width). Returns pixel (x, y), origin top left."""
    f = 1 / math.tan(angle / 2)
    x = (0.5 + f * p[0] / -p[2] / 2 - shift[0]) * width
    y = height / 2 - (f * p[1] / -p[2] / 2 - shift[1]) * width
    return round(x), round(y)
