"""Erzeugt Logo-Varianten und Icons aus branding/logo.png und branding/symbol.png.

Aufruf:  python scripts/make_icons.py

Die Vorlagen haben schwarzen Hintergrund. Daraus entstehen:
  frontend/assets/logo-dark.png    Logo transparent, für dunklen Hintergrund (Kopfzeile)
  frontend/assets/logo-light.png   Logo transparent, weiße Teile dunkel (Anmeldung, Bericht)
  frontend/assets/favicon.ico, icon-180.png, icon-192.png, icon-512.png   Symbol auf Schwarz
"""
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "branding"
OUT = ROOT / "frontend" / "assets"
ACCENT_MAX = 165.0   # hellster Kanal der Akzentfarbe in den Vorlagen (#00a59b)
DARK = np.array([0x16, 0x1A, 0x22], dtype=np.float32)   # --text aus theme.css


def unblack(path: Path) -> Image.Image:
    """Schwarzen Hintergrund in Transparenz umwandeln (Kantenglättung bleibt erhalten)."""
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    mx = rgb.max(axis=2)
    sat = (mx - rgb.min(axis=2)) / np.maximum(mx, 1)            # 0 = weiß/grau, 1 = Akzentfarbe
    ref = 255 * (1 - sat) + ACCENT_MAX * sat                      # Helligkeit der vollen Farbe
    a = np.clip((mx - 12) / (ref - 12), 0, 1) * 255               # Rausch-Schwarz wegschneiden
    safe = np.maximum(a, 1)[..., None]
    col = np.clip(rgb * 255 / safe, 0, 255)
    img = Image.fromarray(np.dstack([col, a]).astype(np.uint8), "RGBA")
    return img.crop(img.getbbox())


def for_light(img: Image.Image) -> Image.Image:
    """Weiße (ungesättigte) Teile dunkel färben, Akzentfarbe behalten."""
    px = np.asarray(img, dtype=np.float32)
    rgb = px[..., :3]
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    w = np.clip(1 - sat / 90, 0, 1)[..., None]                 # 1 = weiß, 0 = farbig
    px[..., :3] = rgb * (1 - w) + DARK * w
    return Image.fromarray(px.astype(np.uint8), "RGBA")


def fit_height(img: Image.Image, h: int) -> Image.Image:
    return img.resize((round(img.width * h / img.height), h), Image.LANCZOS)


def square(img: Image.Image, size: int, pad: float, bg=(0, 0, 0, 255)) -> Image.Image:
    inner = round(size * (1 - 2 * pad))
    scale = inner / max(img.size)
    sym = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), bg)
    canvas.alpha_composite(sym, ((size - sym.width) // 2, (size - sym.height) // 2))
    return canvas


def main() -> None:
    logo = unblack(SRC / "logo.png")
    symbol = unblack(SRC / "symbol.png")

    fit_height(logo, 160).save(OUT / "logo-dark.png", optimize=True)
    fit_height(for_light(logo), 160).save(OUT / "logo-light.png", optimize=True)

    for size in (180, 192, 512):
        square(symbol, size, 0.08).convert("RGB").save(OUT / f"icon-{size}.png", optimize=True)
    square(symbol, 256, 0.04).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    print("Icons erzeugt in", OUT)


if __name__ == "__main__":
    main()
