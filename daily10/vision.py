"""
Text from images: photos of notes, screenshots, handwritten pages and scanned PDF pages.

Each image is shrunk to a size the API accepts, then a vision model on Groq transcribes it:
text as written (headings, lists, tables, formulas) and each diagram described in brackets,
so a figure's labels and arrows still reach topics, questions and model answers. Nothing
else is added: faculty review everything generated from it, as with any upload.
"""

import base64
import io
import logging
import re

from daily10 import config

log = logging.getLogger(__name__)

IMAGE_TYPES = ("png", "jpg", "jpeg", "webp", "gif", "bmp", "tif", "tiff")
MAX_SIDE = 2000          # px: plenty for handwriting, small enough for the API
MAX_BYTES = 3_500_000    # the API takes base64 images up to ~4 MB

PROMPT = """This image is a page of a college course: lecture notes, a textbook page, slides, a
screenshot or an exam paper, possibly handwritten. Transcribe it so it can be studied from.

- Copy all the text exactly as written, in reading order. Keep headings, numbered and bulleted
  lists, and question numbers with their marks, e.g. "(10 Marks)".
- Write tables as Markdown tables and formulas in plain text (e.g. "T = n * log(n)").
- For each diagram, flowchart or figure, write one line:
  [Diagram: what it shows, its boxes or parts, the arrows between them, and its labels]
- Don't add explanations, summaries or anything that isn't on the page.
- If there is no readable text, reply with nothing."""


ANSWER_PROMPT = """This is a photo of a student's handwritten answer to an exam question. Transcribe
exactly what the student wrote, in reading order, so it can be marked.

- Copy the words as written. Do NOT correct mistakes, fill in gaps or improve anything: the
  marks depend on what is really on the page.
- Keep headings, numbering and bullet points. Underlined words: write them as written.
- For each diagram, write one line: [Diagram: what is drawn, its parts and labels]
- Skip crossed-out text. If there is no readable writing, reply with nothing."""


class VisionError(ValueError):
    pass


def prepare(data: bytes) -> bytes:
    """Any common image -> an upright RGB JPEG the API accepts."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
    except UnidentifiedImageError:
        raise VisionError("That image format can't be read. Use PNG or JPEG (iPhone photos: export as JPEG).")
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img.convert("RGBA"), mask=img.convert("RGBA").split()[-1])
        img = bg
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    quality = 88
    while True:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality, optimize=True)
        if buf.tell() <= MAX_BYTES or quality <= 45:
            return buf.getvalue()
        quality -= 12


def _groq_read(jpeg: bytes, prompt: str = PROMPT) -> str:
    from groq import Groq

    keys = [k for k in (config.GROQ_API_KEY, config.GROQ_FALLBACK_API_KEY) if k]
    if not keys:
        raise VisionError("Reading images needs GROQ_API_KEY in .env.")
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
    error = None
    for key in keys:
        try:
            r = Groq(api_key=key).chat.completions.create(
                model=config.VISION_MODEL, temperature=0, max_completion_tokens=4096,
                **({"reasoning_format": "hidden"} if "qwen" in config.VISION_MODEL.lower() else {}),
                messages=[{"role": "user", "content": [{"type": "text", "text": prompt},
                                                       {"type": "image_url", "image_url": {"url": url}}]}])
            text = r.choices[0].message.content or ""
            return re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        except Exception as e:  # rate limit or a key problem: try the fallback key
            error = e
            log.warning("Vision read failed: %s", e)
    if "must be a string" in str(error) or "image" in str(error).lower() and "support" in str(error).lower():
        raise VisionError(f"The model {config.VISION_MODEL} can't read images: set DAILY10_VISION_MODEL to one that can.")
    raise VisionError(f"Couldn't read the image ({type(error).__name__}). Try again in a minute.")


# Swapped out in tests.
reader = _groq_read


def _read_answer(jpeg: bytes) -> str:
    return _groq_read(jpeg, ANSWER_PROMPT)


answer_reader = _read_answer


def transcribe_answer(data: bytes) -> str:
    """A photo of a handwritten answer -> the text as written (not corrected)."""
    return answer_reader(prepare(data)).strip()


def read_image(data: bytes) -> str:
    return reader(prepare(data)).strip()


def read_pdf_pages(path: str, pages: list[int]) -> dict[int, str]:
    """Render scanned (image-only) PDF pages and read them. {page index: text}."""
    import pypdfium2 as pdfium

    pages = pages[: config.MAX_SCANNED_PAGES]
    out = {}
    pdf = pdfium.PdfDocument(path)
    try:
        for i in pages:
            bitmap = pdf[i].render(scale=2).to_pil()
            buf = io.BytesIO()
            bitmap.convert("RGB").save(buf, "PNG")
            out[i] = read_image(buf.getvalue())
    finally:
        pdf.close()
    return out
