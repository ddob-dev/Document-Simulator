"""Degrade a clean PDF into a "scanned" version (rotation + blur + noise)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

# pdf2image imports lazily to avoid hard failure if Poppler missing when unused
try:
    from pdf2image import convert_from_path
except ImportError:  # pragma: no cover
    convert_from_path = None  # type: ignore


def _add_noise(img: Image.Image, amount: int = 15) -> Image.Image:
    """Add per-pixel salt-and-pepper noise."""
    import random as _r

    pixels = img.load()
    w, h = img.size
    for _ in range((w * h) // 200):  # ~0.5% pixels
        x = _r.randint(0, w - 1)
        y = _r.randint(0, h - 1)
        pixels[x, y] = (0, 0, 0) if _r.random() < 0.5 else (255, 255, 255)
    return img


def degrade_pdf(
    input_path: Path,
    output_path: Path,
    rng,
    dpi: int = 150,
    severity: float = 0.35,
) -> None:
    """Convert PDF → images, degrade them, write back to PDF."""
    if convert_from_path is None:
        raise RuntimeError(
            "pdf2image is not available. Install it and Poppler:\n"
            "  pip install pdf2image\n"
            "  https://github.com/oschwartz10612/poppler-windows/releases"
        )

    images = convert_from_path(str(input_path), dpi=dpi)
    degraded: list[Image.Image] = []

    for img in images:
        img = img.convert("RGB")

        # Slight rotation
        angle = rng.uniform(-1.5, 1.5) * (severity * 2)
        img = img.rotate(angle, expand=True, fillcolor=(255, 255, 255))

        # Blur
        if rng.random() < severity:
            img = img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.4, 1.2)))

        # Noise
        if rng.random() < severity:
            img = _add_noise(img)

        # Slight contrast reduction (worn paper look)
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(rng.uniform(0.82, 0.98))

        degraded.append(img)

    if not degraded:
        raise RuntimeError(f"No pages extracted from {input_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    degraded[0].save(
        output_path, "PDF",
        save_all=True, append_images=degraded[1:],
        resolution=dpi,
    )