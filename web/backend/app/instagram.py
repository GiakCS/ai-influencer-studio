"""Foto pronte per il feed di Instagram (condivisione manuale, senza API Meta).

Il feed accetta proporzioni tra 4:5 (verticale) e 1.91:1 (orizzontale): le foto generate sono 3:4,
troppo alte, quindi vanno ritagliate al centro. Oltre 1440 px di larghezza Instagram ridimensiona
comunque, tanto vale mandare un file più leggero.
"""
import io

from PIL import Image

MIN_RATIO = 4 / 5
MAX_RATIO = 1.91
MAX_WIDTH = 1440
JPEG_QUALITY = 90


def fit_for_instagram(data: bytes) -> bytes:
    image = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = image.size
    if width / height < MIN_RATIO:      # troppo verticale: taglia sopra e sotto
        new_height = round(width / MIN_RATIO)
        top = (height - new_height) // 2
        image = image.crop((0, top, width, top + new_height))
    elif width / height > MAX_RATIO:    # troppo orizzontale: taglia ai lati
        new_width = round(height * MAX_RATIO)
        left = (width - new_width) // 2
        image = image.crop((left, 0, left + new_width, height))
    if image.width > MAX_WIDTH:
        image = image.resize((MAX_WIDTH, round(image.height * MAX_WIDTH / image.width)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buffer.getvalue()
