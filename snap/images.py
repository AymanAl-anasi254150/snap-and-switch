"""Load and normalise uploaded photos."""

import base64
import io

from PIL import Image, ImageOps, UnidentifiedImageError

# A phone photo is about 12 to 50 megapixels. Anything far larger is refused
# before decoding so a crafted file cannot exhaust memory.
Image.MAX_IMAGE_PIXELS = 80_000_000

MAX_SIDE_PX = 2400  # enough detail to read small print, small enough to process fast
MIN_SIDE_PX = 600  # below this, small text on a card cannot be read reliably


class PhotoError(ValueError):
    """The upload cannot be used as a card photo. The message is shown to the user."""


def load_photo(data: bytes) -> Image.Image:
    """Decode an uploaded photo into an upright RGB image, at most MAX_SIDE_PX on its long side."""
    if not data:
        raise PhotoError("The file is empty. Choose a photo of a business card.")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Image.DecompressionBombError as exc:
        raise PhotoError("This image is too large. Use a normal phone photo.") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise PhotoError("This file isn't a photo we can read. Use a JPG, PNG or WebP image.") from exc

    img = ImageOps.exif_transpose(img)  # phones store rotation in EXIF instead of rotating pixels
    if img.mode != "RGB":
        img = _to_rgb(img)

    if max(img.size) < MIN_SIDE_PX:
        raise PhotoError(
            f"This photo is {img.width} × {img.height} px, too small to read the text. "
            f"Use a photo at least {MIN_SIDE_PX} px on its longest side."
        )
    img.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX), Image.Resampling.LANCZOS)
    return img


def _to_rgb(img: Image.Image) -> Image.Image:
    """Flatten transparency onto white so cut-out PNGs read like paper."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        paper = Image.new("RGB", rgba.size, (255, 255, 255))
        paper.paste(rgba, mask=rgba.getchannel("A"))
        return paper
    return img.convert("RGB")


def to_data_url(img: Image.Image, max_side: int = 900, quality: int = 85) -> str:
    """Encode a downscaled JPEG preview for the browser."""
    preview = img.copy()
    preview.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    preview.save(buf, format="JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
