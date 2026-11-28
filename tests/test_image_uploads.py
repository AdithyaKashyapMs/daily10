"""Photos, screenshots and scanned PDFs: read by a vision model, grouped into documents."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from daily10 import content, service, vision
from tests.conftest import fresh_database, trusted_client
from tests.test_study import NOTES


@pytest.fixture(autouse=True)
def fresh_db():
    fresh_database()
    yield


def image(fmt="PNG", size=(300, 200), mode="RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, "white").save(buf, fmt)
    return buf.getvalue()


@pytest.fixture
def pages(monkeypatch):
    """Each image read returns the next chunk of NOTES, so photos of pages rebuild the notes."""
    third = len(NOTES) // 3
    chunks = iter([NOTES[:third], NOTES[third:2 * third], NOTES[2 * third:]] * 5)
    seen = []

    def fake(jpeg: bytes) -> str:
        seen.append(jpeg)
        return next(chunks)
    monkeypatch.setattr(vision, "reader", fake)
    return seen


def test_images_are_shrunk_and_made_jpeg_for_the_api():
    big = vision.prepare(image(size=(4000, 3000)))
    assert big[:2] == b"\xff\xd8"                      # JPEG
    assert max(Image.open(io.BytesIO(big)).size) == vision.MAX_SIDE
    assert vision.prepare(image(mode="RGBA"))[:2] == b"\xff\xd8"   # transparent screenshot
    with pytest.raises(vision.VisionError):
        vision.prepare(b"not an image")


def test_an_image_file_is_read(tmp_path, pages):
    p = tmp_path / "page.jpg"
    p.write_bytes(image("JPEG"))
    assert "deadlock" in content.read_file(str(p)).lower() and len(pages) == 1


def test_heic_gets_a_clear_message(tmp_path):
    p = tmp_path / "IMG_1.heic"
    p.write_bytes(b"x")
    with pytest.raises(ValueError, match="JPEG"):
        content.read_file(str(p))


def test_scanned_pdf_pages_are_read_as_images(tmp_path, pages):
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(300, 400)
    w.add_blank_page(300, 400)
    p = tmp_path / "scan.pdf"
    with open(p, "wb") as f:
        w.write(f)
    text = content.read_file(str(p))
    assert len(pages) == 2 and "Banker" in text


def test_photos_uploaded_together_become_one_set_of_notes(pages, monkeypatch):
    from daily10 import main

    service.create_subject("cs501", "Operating Systems", "CSE", 5)
    c = trusted_client(monkeypatch)
    files = [("files", (f"IMG_{i}.jpg", image("JPEG"), "image/jpeg")) for i in range(3)]
    assert c.post("/study/subjects/CS501/notes", files=files).json()["topics_added"] >= 1
    sources = {t["source"] for t in service.topic_overview("CS501")}
    assert all(s.startswith("IMG_0.jpg + 2 more pages") for s in sources)

    # a past paper photographed in two pages
    paper = [("files", ("paper_2024_p1.png", image(), "image/png")), ("files", ("paper_2024_p2.png", image(), "image/png"))]
    pages.clear()
    vision.reader = lambda jpeg: "1. Explain paging and the page table. (10 Marks)"
    r = c.post("/study/subjects/CS501/past-papers", files=paper, data={"year": "2024"})
    assert r.status_code == 200 and r.json()["questions_found"] >= 1


def test_an_unreadable_image_is_a_clear_error(monkeypatch):
    from daily10 import main

    service.create_subject("cs501", "Operating Systems", "CSE", 5)
    monkeypatch.setattr(vision, "reader", lambda jpeg: "  ")
    r = trusted_client(monkeypatch).post("/study/subjects/CS501/notes", files=[("files", ("blank.png", image(), "image/png"))])
    assert r.status_code == 422 and "blank.png" in r.json()["detail"]
