"""Tests for deduplication, PDF pipeline + OCR fallback, enrichment, and upload-pdf API."""

from __future__ import annotations

from pathlib import Path

import fitz
import httpx
import pytest
from app.config import Settings
from app.main import create_app
from app.services.dedup import (
    build_dedup_keys,
    compute_dedup_hash,
    normalize_email,
    normalize_phone,
    to_e164_hint,
)
from app.services.enrichment import enrich_website, parse_enrichment_html
from app.services.pdf_pipeline import (
    PDFValidationError,
    extract_leads_from_pdf_bytes,
    validate_pdf_bytes,
)
from fastapi.testclient import TestClient


def _make_text_pdf(text: str) -> bytes:
    """Create a minimal valid digital PDF using PyMuPDF."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 60), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _make_blank_pdf() -> bytes:
    """Create a minimal valid PDF with no extractable digital text (simulates scanned page)."""
    doc = fitz.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


def test_dedup_normalization_and_e164():
    assert normalize_email("  Sales@Acme.COM ") == "sales@acme.com"
    assert normalize_email("not-an-email") is None
    assert normalize_email("") is None

    assert normalize_phone("+91 98765-43210") == "919876543210"
    assert normalize_phone("12345") is None

    assert to_e164_hint("98765 43210") == "+919876543210"
    assert to_e164_hint("+1 (415) 555-0199") == "+14155550199"
    assert to_e164_hint("09876543210") == "+919876543210"

    h1 = compute_dedup_hash("Acme Dental Clinic!", "Mumbai")
    h2 = compute_dedup_hash("  acme  dental clinic ", "mumbai ")
    assert h1 == h2
    assert len(h1) == 24

    keys = build_dedup_keys(
        business_name="Acme Clinic",
        city="Pune",
        email="Info@Acme.in",
        phone="98765-43210",
    )
    assert keys.email_normalized == "info@acme.in"
    assert keys.phone_normalized == "9876543210"
    assert keys.phone_e164_hint == "+919876543210"


def test_pdf_validation_rejects_bad_header_and_oversize():
    with pytest.raises(PDFValidationError, match="%PDF-"):
        validate_pdf_bytes(b"not a pdf file")

    with pytest.raises(PDFValidationError, match="empty"):
        validate_pdf_bytes(b"")

    with pytest.raises(PDFValidationError, match="maximum allowed size"):
        validate_pdf_bytes(b"%PDF-1.4" + b"0" * (2 * 1024 * 1024), max_size_mb=1)


def test_pdf_pipeline_extracts_digital_leads():
    sample_text = (
        "Business Name: Sharma Electronics\n"
        "Contact: Rajesh Sharma\n"
        "Email: rajesh@sharmaelec.in\n"
        "Phone: +91 98200 11223\n"
        "City: Jaipur\n"
        "Category: Retail Shop\n"
        "Website: https://sharmaelec.in\n\n"
        "Business Name: Nova Dental Studio\n"
        "Contact: Dr. Meera Patel\n"
        "Email: hello@novadental.com\n"
        "Phone: 9811122334\n"
        "City: Ahmedabad\n"
        "Category: Clinic\n"
    )
    pdf_bytes = _make_text_pdf(sample_text)
    result = extract_leads_from_pdf_bytes(pdf_bytes)

    assert result.page_count == 1
    assert result.digital_text_pages == 1
    assert len(result.candidates) == 2
    names = {c.business_name for c in result.candidates}
    assert "Sharma Electronics" in names
    assert "Nova Dental Studio" in names

    sharma = next(c for c in result.candidates if "Sharma" in c.business_name)
    assert sharma.email == "rajesh@sharmaelec.in"
    assert sharma.city == "Jaipur"
    assert sharma.website == "https://sharmaelec.in"


def test_pdf_pipeline_scanned_page_graceful_ocr_fallback(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.services.pdf_pipeline.is_tesseract_available", lambda: False)
    result = extract_leads_from_pdf_bytes(_make_blank_pdf())

    assert result.page_count == 1
    assert result.ocr_pages == 0
    assert any("ocr_unavailable" in w or "tesseract_not_installed" in w for w in result.warnings)


def test_enrichment_html_parser_extracts_signals():
    html = """
    <html>
      <head>
        <title>Best Bakery in Pune</title>
      </head>
      <body>
        <a href="https://instagram.com/bestbakerypune">IG</a>
        <a href="https://linkedin.com/company/bestbakery">LI</a>
      </body>
    </html>
    """
    data = parse_enrichment_html("http://bestbakery.example", html, 200)
    assert data["title"] == "Best Bakery in Pune"
    assert data["has_ssl"] is False
    assert data["has_viewport"] is False
    assert data["has_chat_widget"] is False
    assert data["has_booking_widget"] is False
    assert data["social_links"]["instagram"] == "https://instagram.com/bestbakerypune"
    assert data["social_links"]["linkedin"] == "https://linkedin.com/company/bestbakery"
    assert len(data["pain_points"]) >= 4


@pytest.mark.asyncio
async def test_enrich_website_blocks_ssrf_and_parses_public_mock():
    status, blocked = await enrich_website(
        "http://127.0.0.1:8000/secret",
        resolver=lambda host, port: ["127.0.0.1"],
    )
    assert status == "blocked_ssrf"
    assert "not allowed" in blocked["error"].lower() or "blocked" in blocked["error"].lower()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text="<html><head><title>Acme</title><meta name='viewport' content='width=device-width'></head></html>",
            headers={"content-type": "text/html"},
        )

    status_ok, data = await enrich_website(
        "https://acme.example",
        resolver=lambda host, port: ["93.184.216.34"],
        transport=httpx.MockTransport(handler),
    )
    assert status_ok == "success"
    assert data["has_ssl"] is True
    assert data["has_viewport"] is True
    assert data["title"] == "Acme"


def test_upload_pdf_api_imports_and_deduplicates(tmp_path: Path):
    settings = Settings(
        data_dir=tmp_path / "data",
        db_path=tmp_path / "data" / "test.db",
        upload_dir=tmp_path / "data" / "uploads",
        master_key_path=tmp_path / "data" / ".master.key",
    )
    pdf_bytes = _make_text_pdf(
        "Business Name: Lotus Salon\n"
        "Email: lotus@salon.in\n"
        "Phone: 9876500112\n"
        "City: Delhi\n"
    )

    with TestClient(create_app(settings)) as client:
        # Reject non-PDF
        bad = client.post(
            "/api/leads/upload-pdf",
            files={"file": ("bad.txt", b"hello world", "text/plain")},
        )
        assert bad.status_code == 400

        # First upload creates 1 lead
        resp1 = client.post(
            "/api/leads/upload-pdf?sync=true",
            files={"file": ("leads.pdf", pdf_bytes, "application/pdf")},
        )
        assert resp1.status_code == 202
        job1 = resp1.json()
        assert job1["status"] == "completed"
        assert job1["created_leads"] == 1
        assert job1["duplicate_leads"] == 0

        # Re-upload deduplicates the same lead
        resp2 = client.post(
            "/api/leads/upload-pdf?sync=true",
            files={"file": ("leads.pdf", pdf_bytes, "application/pdf")},
        )
        assert resp2.status_code == 202
        job2 = resp2.json()
        assert job2["created_leads"] == 0
        assert job2["duplicate_leads"] == 1


def test_upload_pdf_sanitizes_windows_backslashes(tmp_path: Path):
    settings = Settings(
        data_dir=tmp_path / "data",
        db_path=tmp_path / "data" / "test.db",
        upload_dir=tmp_path / "data" / "uploads",
        master_key_path=tmp_path / "data" / ".master.key",
    )
    pdf_bytes = _make_text_pdf("Business Name: Win Test\nPhone: 9811002233\n")

    with TestClient(create_app(settings)) as client:
        resp = client.post(
            "/api/leads/upload-pdf",
            files={"file": (r"..\..\evil_win.pdf", pdf_bytes, "application/pdf")},
        )
        assert resp.status_code == 202
        filename = resp.json()["filename"]
        assert filename == "evil_win.pdf"
        assert "\\" not in filename


def test_dedup_indian_phone_10digit_vs_cc91(tmp_path: Path):
    from app.services.dedup import phone_dedup_variants

    assert set(phone_dedup_variants("9876543210")) == {"9876543210", "919876543210"}
    assert set(phone_dedup_variants("919876543210")) == {"919876543210", "9876543210"}
    assert phone_dedup_variants("14155550199") == ["14155550199"]

    settings = Settings(
        data_dir=tmp_path / "data",
        db_path=tmp_path / "data" / "test.db",
        upload_dir=tmp_path / "data" / "uploads",
        master_key_path=tmp_path / "data" / ".master.key",
    )
    with TestClient(create_app(settings)) as client:
        first = client.post(
            "/api/leads",
            json={"business_name": "Alpha Dental", "phone": "9876543210"},
        )
        assert first.status_code == 201

        dup = client.post(
            "/api/leads",
            json={"business_name": "Beta Dental", "phone": "+91 98765 43210"},
        )
        assert dup.status_code == 409

