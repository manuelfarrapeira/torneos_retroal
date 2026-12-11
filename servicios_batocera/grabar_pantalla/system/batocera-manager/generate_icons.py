
import math
import struct
import zlib

from pathlib import Path


OUTPUT = Path(__file__).resolve().parent / "web/assets/icons"


def make_png(size):

    pixels = bytearray(size * size * 4)

    def set_pixel(x, y, color):

        if 0 <= x < size and 0 <= y < size:

            pos = (y * size + x) * 4

            pixels[pos:pos + 4] = bytes(color)

    def rounded_rect(x, y, w, h, radius, color):

        for py in range(y, y + h):

            for px in range(x, x + w):

                cx = min(max(px, x + radius), x + w - radius)
                cy = min(max(py, y + radius), y + h - radius)

                if (px - cx) ** 2 + (py - cy) ** 2 <= radius ** 2:
                    set_pixel(px, py, color)

    def circle(cx, cy, radius, color):

        for y in range(cy - radius, cy + radius + 1):

            for x in range(cx - radius, cx + radius + 1):

                if (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2:
                    set_pixel(x, y, color)

    scale = size / 512

    def S(value):
        return round(value * scale)

    blue_dark = (23, 37, 84, 255)
    blue = (37, 99, 235, 255)
    white = (255, 255, 255, 255)

    rounded_rect(
        0, 0, size, size,
        S(112), blue_dark
    )

    rounded_rect(
        S(60), S(60), S(392), S(392),
        S(100), blue
    )

    # Mando

    rounded_rect(
        S(145), S(188), S(222), S(140),
        S(60), white
    )

    circle(S(145), S(250), S(61), white)
    circle(S(367), S(250), S(61), white)

    # Cruceta

    rounded_rect(
        S(146), S(224), S(18), S(70),
        S(8), blue
    )

    rounded_rect(
        S(120), S(250), S(70), S(18),
        S(8), blue
    )

    # Botones

    circle(S(337), S(244), S(15), blue)
    circle(S(375), S(278), S(15), blue)

    # Detalle central

    rounded_rect(
        S(230), S(228), S(52), S(13),
        S(6), blue
    )

    def chunk(name, data):

        return (
            struct.pack(">I", len(data)) +
            name + data +
            struct.pack(">I", zlib.crc32(name + data) & 0xffffffff)
        )

    raw = bytearray()

    for y in range(size):

        raw.append(0)

        start = y * size * 4

        raw.extend(
            pixels[start:start + size * 4]
        )

    png = (
        b"\x89PNG\r\n\x1a\n" +
        chunk(
            b"IHDR",
            struct.pack(
                ">IIBBBBB",
                size, size, 8, 6, 0, 0, 0
            )
        ) +
        chunk(
            b"IDAT",
            zlib.compress(bytes(raw), 9)
        ) +
        chunk(b"IEND", b"")
    )

    return png


def main():

    OUTPUT.mkdir(parents=True, exist_ok=True)

    for filename, size in (
        ("icon-192.png", 192),
        ("icon-512.png", 512),
        ("apple-touch-icon.png", 180)
    ):

        path = OUTPUT / filename

        path.write_bytes(make_png(size))

        print("Generado:", path)


if __name__ == "__main__":
    main()
