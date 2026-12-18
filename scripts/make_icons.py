"""Erzeugt Logo-Varianten und Icons aus branding/logo.png und branding/symbol.png.

Aufruf:  python scripts/make_icons.py

  branding/logo.png    Schriftzug auf schwarzem Hintergrund (weiß + Akzentfarbe)
  branding/symbol.png  quadratisches App-Icon (darf transparente, runde Ecken haben)

Daraus entstehen in frontend/assets/:
  logo-dark.png    Logo transparent, für dunklen Hintergrund (Kopfzeile)
  logo-light.png   Logo transparent, weiße Teile dunkel (Anmeldung, Bericht)
  favicon.ico, icon-180.png, icon-192.png, icon-512.png, icon-maskable-512.png
"""
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "branding"
OUT = ROOT / "frontend" / "assets"
DARK = np.array([0x16, 0x1A, 0x22], dtype=np.float32)   # --text aus theme.css
WHITE = np.array([255, 255, 255], dtype=np.float32)


def accent_color(rgb: np.ndarray) -> np.ndarray:
    """Häufigste kräftige Farbe der Vorlage = Akzentfarbe."""
    px = rgb.reshape(-1, 3).astype(int)
    sat = px.max(axis=1) - px.min(axis=1)
    common = Counter(map(tuple, px[sat > 60])).most_common(1)[0][0]
    return np.array(common, dtype=np.float32)


def unblack(path: Path) -> tuple[Image.Image, np.ndarray]:
    """Schwarzen Hintergrund entfernen. Jeder Pixel ist eine Mischung aus Schwarz und
    Weiß bzw. Akzentfarbe; daraus Deckkraft und reine Farbe zurückrechnen."""
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    acc = accent_color(rgb)
    mx = rgb.max(axis=2)
    chroma = mx - rgb.min(axis=2)
    acc_chroma = acc.max() - acc.min()
    # Anteil Akzentfarbe: Sättigung relativ zur Akzentfarbe (0 = weiß, 1 = Akzent)
    s = np.clip((chroma / np.maximum(mx, 1)) / (acc_chroma / acc.max()), 0, 1)[..., None]
    full = WHITE * (1 - s) + acc * s                       # reine Farbe ohne Schwarz
    a = np.clip(mx / full.max(axis=2), 0, 1)
    a = np.clip((a - 0.04) / 0.96, 0, 1) * 255             # Rausch-Schwarz wegschneiden
    img = Image.fromarray(np.dstack([full, a]).astype(np.uint8), "RGBA")
    return img.crop(img.getbbox()), acc


def for_light(img: Image.Image, acc: np.ndarray) -> Image.Image:
    """Weiße Teile dunkel färben, Akzentfarbe behalten."""
    px = np.asarray(img, dtype=np.float32).copy()
    rgb = px[..., :3]
    s = np.clip(np.linalg.norm(rgb - WHITE, axis=2) / np.linalg.norm(acc - WHITE), 0, 1)[..., None]
    px[..., :3] = DARK * (1 - s) + rgb * s
    return Image.fromarray(px.astype(np.uint8), "RGBA")


def fit_height(img: Image.Image, h: int) -> Image.Image:
    return img.resize((round(img.width * h / img.height), h), Image.LANCZOS)


def main() -> None:
    logo, acc = unblack(SRC / "logo.png")
    fit_height(logo, 160).save(OUT / "logo-dark.png", optimize=True)
    fit_height(for_light(logo, acc), 160).save(OUT / "logo-light.png", optimize=True)

    icon = Image.open(SRC / "symbol.png").convert("RGBA")
    for size in (192, 512):
        icon.resize((size, size), Image.LANCZOS).save(OUT / f"icon-{size}.png", optimize=True)
    # iOS rundet selbst ab und füllt Transparenz schwarz -> volles Quadrat ohne Ecken
    touch = Image.new("RGBA", icon.size, (0, 0, 0, 255))
    touch.alpha_composite(icon)
    touch.convert("RGB").resize((180, 180), Image.LANCZOS).save(OUT / "icon-180.png", optimize=True)
    icon.resize((256, 256), Image.LANCZOS).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    # "maskable" für Android/Chrome: Motiv in der sicheren Zone (80 %), Rand in Hintergrundfarbe
    mask = Image.new("RGBA", (512, 512), (0, 0, 0, 255))
    inner = icon.resize((410, 410), Image.LANCZOS)
    mask.alpha_composite(inner, (51, 51))
    mask.convert("RGB").save(OUT / "icon-maskable-512.png", optimize=True)
    print("Icons erzeugt in", OUT, "– Akzentfarbe", "#%02x%02x%02x" % tuple(int(v) for v in acc))


if __name__ == "__main__":
    main()
