"""Image validation and normalisation. Moved unchanged from main.py."""
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_SIDE = 2048
ALLOWED_FORMATS = {"JPEG": "jpeg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}


def prepare_image(raw: bytes):
    """Validate, normalize and resize an uploaded image before sending it to Bedrock."""
    if not raw:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large. Please upload an image under 8 MB.")

    try:
        image = Image.open(BytesIO(raw))
        image.verify()
        image = Image.open(BytesIO(raw))
        image.seek(0)  # Use the first frame for animated formats.
        original_format = (image.format or "").upper()
        if original_format not in ALLOWED_FORMATS:
            raise HTTPException(status_code=415, detail="Use a JPEG, PNG, WebP or GIF image.")
        image = image.convert("RGB")
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        output = BytesIO()
        image.save(output, format="JPEG", quality=88, optimize=True)
        data = output.getvalue()
        if len(data) > 3_700_000:
            output = BytesIO()
            image.save(output, format="JPEG", quality=75, optimize=True)
            data = output.getvalue()
        return data, "jpeg"
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(status_code=400, detail="The file could not be read as a valid image.")
