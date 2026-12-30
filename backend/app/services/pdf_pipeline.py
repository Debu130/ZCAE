"""Digital & scanned PDF ingestion pipeline with PyMuPDF, pdfplumber, and optional OCR."""

from __future__ import annotations

import io
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
import pdfplumber

from app.services.language import detect_language

PDF_MAGIC_HEADER = b"%PDF-"
DEFAULT_MAX_PDF_SIZE_MB = 25
DEFAULT_MAX_PDF_PAGES = 100
SCANNED_TEXT_THRESHOLD = 40

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s\-\.]?)?(?:\(?\d{2,5}\)?[\s\-\.]?)?\d{3,5}[\s\-\.]?\d{3,5}")
_URL_RE = re.compile(r"\b(?:https?://|www\.)[^\s,;<>\"')\]]+", flags=re.IGNORECASE)
_DOMAIN_RE = re.compile(
    r"\b([a-zA-Z0-9\-]+\.(?:com|in|co\.in|org|net|io|biz|info|shop|store))\b",
    flags=re.IGNORECASE,
)

_LABELED_LINE_RE = re.compile(
    r"^(business(?:\s+name)?|company(?:\s+name)?|shop(?:\s+name)?|name|store|"
    r"contact(?:\s+person|\s+name)?|owner|founder|director|"
    r"email|e-mail|mail|phone|mobile|mob|tel|whatsapp|contact\s+no|call|"
    r"website|web|site|url|city|location|address|category|industry|type|service|"
    r"linkedin|instagram|facebook)\s*[:\-–]\s*(.+)$",
    flags=re.IGNORECASE,
)

_SOCIAL_KEYS = {
    "linkedin.com": "linkedin",
    "instagram.com": "instagram",
    "facebook.com": "facebook",
    "fb.com": "facebook",
    "wa.me": "whatsapp",
    "api.whatsapp.com": "whatsapp",
    "twitter.com": "twitter",
    "x.com": "twitter",
}


class PDFValidationError(ValueError):
    """Raised when an uploaded PDF fails validation (magic header, size, corruption)."""


@dataclass(slots=True)
class LeadCandidate:
    business_name: str
    contact_name: str | None = None
    email: str | None = None
    phone: str | None = None
    website: str | None = None
    socials: dict[str, str] = field(default_factory=dict)
    city: str | None = None
    category: str | None = None
    language: str = "en"
    raw_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "business_name": self.business_name,
            "contact_name": self.contact_name,
            "email": self.email,
            "phone": self.phone,
            "website": self.website,
            "socials": dict(self.socials),
            "city": self.city,
            "category": self.category,
            "language": self.language,
            "raw_text": self.raw_text,
        }


@dataclass(slots=True)
class PDFExtractionResult:
    page_count: int
    pages_processed: int
    digital_text_pages: int
    ocr_pages: int
    table_rows_count: int
    raw_text: str
    candidates: list[LeadCandidate]
    warnings: list[str]
    ocr_available: bool


def validate_pdf_bytes(
    content: bytes,
    *,
    max_size_mb: int = DEFAULT_MAX_PDF_SIZE_MB,
) -> None:
    """Validate PDF magic header and file size cap."""
    if not content:
        raise PDFValidationError("Uploaded PDF file is empty.")
    max_bytes = max_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise PDFValidationError(
            f"PDF exceeds maximum allowed size of {max_size_mb} MB."
        )
    if not content[:5].startswith(PDF_MAGIC_HEADER):
        raise PDFValidationError(
            "Invalid file format: missing '%PDF-' magic header."
        )


def is_tesseract_available() -> bool:
    """Return True if the system tesseract binary is installed on PATH."""
    return shutil.which("tesseract") is not None


def _ocr_page_pixmap(page: fitz.Page) -> str:
    """Render a PyMuPDF page to PNG bytes and run pytesseract (no poppler required)."""
    import pytesseract
    from PIL import Image

    pix = page.get_pixmap(dpi=200)
    png_bytes = pix.tobytes("png")
    image = Image.open(io.BytesIO(png_bytes))
    try:
        return pytesseract.image_to_string(image, lang="eng+hin")
    except Exception:
        return pytesseract.image_to_string(image)


def _normalize_website_url(raw: str) -> str:
    cleaned = raw.strip().rstrip(".,;)")
    if cleaned.lower().startswith(("http://", "https://")):
        return cleaned
    return f"https://{cleaned}"


def _extract_urls_and_socials(text: str) -> tuple[str | None, dict[str, str]]:
    website: str | None = None
    socials: dict[str, str] = {}

    for match in _URL_RE.findall(text):
        url = _normalize_website_url(match)
        lower_url = url.lower()
        matched_social = False
        for host, key in _SOCIAL_KEYS.items():
            if host in lower_url:
                socials.setdefault(key, url)
                matched_social = True
                break
        if not matched_social and website is None:
            website = url

    if website is None:
        # Fallback to bare domain matching, ignoring email domains.
        email_domains = {
            e.split("@", 1)[1].lower() for e in _EMAIL_RE.findall(text) if "@" in e
        }
        for match in _DOMAIN_RE.findall(text):
            domain = match.lower().strip(".")
            if domain in email_domains:
                continue
            if any(host in domain for host in _SOCIAL_KEYS):
                continue
            website = f"https://{domain}"
            break

    return website, socials


def _extract_first_phone(text: str) -> str | None:
    for match in _PHONE_RE.findall(text):
        digits = "".join(ch for ch in match if ch.isdigit())
        # Filter out obvious years/dates or short numbers
        if 8 <= len(digits) <= 15:
            return match.strip()
    return None


def _extract_first_email(text: str) -> str | None:
    matches = _EMAIL_RE.findall(text)
    return matches[0].strip() if matches else None


def _map_header_name(header: str) -> str | None:
    norm = re.sub(r"[^a-z0-9]+", " ", header.strip().lower()).strip()
    if not norm:
        return None
    if any(k in norm for k in ("business", "company", "shop", "store", "firm", "organization")):
        return "business_name"
    if norm in {"name", "lead", "client"}:
        return "business_name"
    if any(k in norm for k in ("contact", "owner", "founder", "person", "director")):
        if "no" in norm or "num" in norm or "phone" in norm or "mob" in norm:
            return "phone"
        return "contact_name"
    if "email" in norm or "mail" in norm:
        return "email"
    if any(k in norm for k in ("phone", "mobile", "mob", "tel", "whatsapp", "cell")):
        return "phone"
    if any(k in norm for k in ("website", "web", "site", "url")):
        return "website"
    if any(k in norm for k in ("city", "location", "town", "area", "state")):
        return "city"
    if any(k in norm for k in ("category", "industry", "type", "sector", "service", "niche")):
        return "category"
    if "linkedin" in norm:
        return "linkedin"
    if "instagram" in norm:
        return "instagram"
    if "facebook" in norm:
        return "facebook"
    return None


def _candidates_from_tables(tables: list[list[list[str | None]]]) -> list[LeadCandidate]:
    candidates: list[LeadCandidate] = []
    for table in tables:
        if not table or len(table) < 2:
            continue
        header_row = [str(cell or "").strip() for cell in table[0]]
        col_map = [_map_header_name(h) for h in header_row]
        if not any(col_map):
            continue

        for row in table[1:]:
            if not row:
                continue
            cells = [str(cell or "").strip() for cell in row]
            if not any(cells):
                continue

            record: dict[str, Any] = {"socials": {}}
            for idx, val in enumerate(cells):
                if idx >= len(col_map) or not val:
                    continue
                field_name = col_map[idx]
                if not field_name:
                    continue
                if field_name in {"linkedin", "instagram", "facebook"}:
                    record["socials"][field_name] = _normalize_website_url(val)
                elif field_name == "website":
                    record["website"] = _normalize_website_url(val)
                elif not record.get(field_name):
                    record[field_name] = val

            raw_line = " | ".join(c for c in cells if c)
            email = record.get("email") or _extract_first_email(raw_line)
            phone = record.get("phone") or _extract_first_phone(raw_line)
            website = record.get("website")
            socials = dict(record.get("socials") or {})
            if not website or not socials:
                det_web, det_soc = _extract_urls_and_socials(raw_line)
                website = website or det_web
                for k, v in det_soc.items():
                    socials.setdefault(k, v)

            business_name = record.get("business_name")
            if not business_name:
                continue

            candidates.append(
                LeadCandidate(
                    business_name=business_name,
                    contact_name=record.get("contact_name"),
                    email=email,
                    phone=phone,
                    website=website,
                    socials=socials,
                    city=record.get("city"),
                    category=record.get("category"),
                    language=detect_language(raw_line),
                    raw_text=raw_line,
                )
            )
    return candidates


def _parse_labeled_block(block: str) -> LeadCandidate | None:
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    if not lines:
        return None

    fields: dict[str, Any] = {"socials": {}}
    labeled_hits = 0

    for line in lines:
        match = _LABELED_LINE_RE.match(line)
        if not match:
            continue
        labeled_hits += 1
        raw_label = match.group(1).lower()
        value = match.group(2).strip()
        if not value:
            continue
        if any(k in raw_label for k in ("business", "company", "shop", "store")) or raw_label == "name":
            fields.setdefault("business_name", value)
        elif any(k in raw_label for k in ("contact", "owner", "founder", "director")):
            if "no" in raw_label or "phone" in raw_label:
                fields.setdefault("phone", value)
            else:
                fields.setdefault("contact_name", value)
        elif "mail" in raw_label:
            fields.setdefault("email", _extract_first_email(value) or value)
        elif any(k in raw_label for k in ("phone", "mobile", "mob", "tel", "whatsapp", "call")):
            fields.setdefault("phone", value)
        elif any(k in raw_label for k in ("web", "site", "url")):
            fields.setdefault("website", _normalize_website_url(value))
        elif any(k in raw_label for k in ("city", "location", "address")):
            fields.setdefault("city", value)
        elif any(k in raw_label for k in ("category", "industry", "type", "service")):
            fields.setdefault("category", value)
        elif "linkedin" in raw_label:
            fields["socials"].setdefault("linkedin", _normalize_website_url(value))
        elif "instagram" in raw_label:
            fields["socials"].setdefault("instagram", _normalize_website_url(value))
        elif "facebook" in raw_label:
            fields["socials"].setdefault("facebook", _normalize_website_url(value))

    email = fields.get("email") or _extract_first_email(block)
    phone = fields.get("phone") or _extract_first_phone(block)
    website = fields.get("website")
    socials = dict(fields.get("socials") or {})
    det_web, det_soc = _extract_urls_and_socials(block)
    website = website or det_web
    for k, v in det_soc.items():
        socials.setdefault(k, v)

    business_name = fields.get("business_name")
    if not business_name and (email or phone or website):
        # Use first non-labeled line if it looks like a business heading.
        for line in lines:
            if not _LABELED_LINE_RE.match(line) and "@" not in line and not line.lower().startswith("http"):
                candidate_name = line.strip(" -•*:")
                if 2 <= len(candidate_name) <= 100:
                    business_name = candidate_name
                    break

    if not business_name:
        return None
    if labeled_hits == 0 and not (email or phone):
        return None

    return LeadCandidate(
        business_name=business_name,
        contact_name=fields.get("contact_name"),
        email=email,
        phone=phone,
        website=website,
        socials=socials,
        city=fields.get("city"),
        category=fields.get("category"),
        language=detect_language(block),
        raw_text=block.strip(),
    )


def _candidates_from_text(text: str) -> list[LeadCandidate]:
    """Heuristically split free-form PDF text into business lead blocks."""
    if not text.strip():
        return []

    # Split on blank lines, horizontal rules, or repeated "Business Name:" headers.
    normalized = text.replace("\r\n", "\n")
    blocks = re.split(
        r"\n\s*\n+|(?:\n[-=]{3,}\n)|(?=\n(?:Business(?:\s+Name)?|Company(?:\s+Name)?|Shop(?:\s+Name)?)\s*[:\-–])",
        normalized,
        flags=re.IGNORECASE,
    )

    candidates: list[LeadCandidate] = []
    for block in blocks:
        cand = _parse_labeled_block(block)
        if cand:
            candidates.append(cand)

    # Single-document fallback: if no blocks matched, treat entire text as one candidate
    # only when contact signals exist.
    if not candidates:
        email = _extract_first_email(normalized)
        phone = _extract_first_phone(normalized)
        website, socials = _extract_urls_and_socials(normalized)
        if email or phone or website:
            lines = [ln.strip() for ln in normalized.splitlines() if ln.strip()]
            first_line = lines[0][:100] if lines else "Unnamed Business"
            candidates.append(
                LeadCandidate(
                    business_name=first_line,
                    email=email,
                    phone=phone,
                    website=website,
                    socials=socials,
                    language=detect_language(normalized),
                    raw_text=normalized[:2000],
                )
            )
    return candidates


def _dedupe_candidates(candidates: list[LeadCandidate]) -> list[LeadCandidate]:
    seen: set[str] = set()
    unique: list[LeadCandidate] = []
    for cand in candidates:
        key = (
            f"{cand.business_name.strip().lower()}|"
            f"{(cand.email or '').strip().lower()}|"
            f"{''.join(ch for ch in (cand.phone or '') if ch.isdigit())}"
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(cand)
    return unique


def extract_leads_from_pdf_bytes(
    content: bytes,
    *,
    max_size_mb: int = DEFAULT_MAX_PDF_SIZE_MB,
    max_pages: int = DEFAULT_MAX_PDF_PAGES,
) -> PDFExtractionResult:
    """Validate and extract structured lead candidates from a digital or scanned PDF."""
    validate_pdf_bytes(content, max_size_mb=max_size_mb)

    warnings: list[str] = []
    ocr_available = is_tesseract_available()
    page_texts: list[str] = []
    digital_text_pages = 0
    ocr_pages = 0
    scanned_without_ocr = 0

    try:
        doc = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError(f"Failed to open PDF document: {exc}") from exc

    with doc:
        page_count = len(doc)
        pages_to_process = min(page_count, max_pages)
        if page_count > max_pages:
            warnings.append(
                f"pdf_page_limit_reached: PDF has {page_count} pages; processed first {max_pages}."
            )

        for idx in range(pages_to_process):
            page = doc[idx]
            text = (page.get_text("text") or "").strip()
            if len(text) >= SCANNED_TEXT_THRESHOLD:
                digital_text_pages += 1
                page_texts.append(text)
            else:
                if ocr_available:
                    try:
                        ocr_text = _ocr_page_pixmap(page).strip()
                        if ocr_text:
                            ocr_pages += 1
                            page_texts.append(ocr_text)
                        elif text:
                            page_texts.append(text)
                    except Exception as exc:
                        warnings.append(f"ocr_failed_page_{idx + 1}: {exc}")
                        if text:
                            page_texts.append(text)
                else:
                    scanned_without_ocr += 1
                    if text:
                        page_texts.append(text)

    if scanned_without_ocr > 0 and not ocr_available:
        warnings.append(
            "ocr_unavailable: tesseract_not_installed — "
            f"{scanned_without_ocr} low-text/scanned page(s) could not be OCR-processed."
        )

    # Extract tables using pdfplumber
    extracted_tables: list[list[list[str | None]]] = []
    table_rows_count = 0
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages[:pages_to_process]:
                tables = page.extract_tables() or []
                for tbl in tables:
                    if tbl:
                        extracted_tables.append(tbl)
                        table_rows_count += max(0, len(tbl) - 1)
    except Exception as exc:
        warnings.append(f"table_extraction_warning: {exc}")

    table_candidates = _candidates_from_tables(extracted_tables)
    raw_text = "\n\n".join(page_texts)
    text_candidates = _candidates_from_text(raw_text) if not table_candidates else []

    candidates = _dedupe_candidates(table_candidates + text_candidates)
    if not candidates:
        warnings.append("no_lead_candidates_found: Could not detect structured business leads.")

    return PDFExtractionResult(
        page_count=page_count,
        pages_processed=pages_to_process,
        digital_text_pages=digital_text_pages,
        ocr_pages=ocr_pages,
        table_rows_count=table_rows_count,
        raw_text=raw_text,
        candidates=candidates,
        warnings=warnings,
        ocr_available=ocr_available,
    )


def extract_leads_from_pdf_file(
    file_path: Path,
    *,
    max_size_mb: int = DEFAULT_MAX_PDF_SIZE_MB,
    max_pages: int = DEFAULT_MAX_PDF_PAGES,
) -> PDFExtractionResult:
    """Read a PDF file from disk and run extraction."""
    return extract_leads_from_pdf_bytes(
        file_path.read_bytes(),
        max_size_mb=max_size_mb,
        max_pages=max_pages,
    )
