"""Tesseract OCR service for image and PDF complaint uploads."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import List

from PIL import Image, UnidentifiedImageError


@dataclass
class OcrResult:
    """Extracted text and metadata from an uploaded image or PDF."""

    text: str
    backend: str
    pages_processed: int


class OcrService:
    """Extracts complaint text from images and PDFs with graceful error handling."""

    @staticmethod
    def _configure_tesseract() -> str | None:
        try:
            import pytesseract  # type: ignore
        except ImportError:
            return None

        candidates = [
            os.getenv("TESSERACT_CMD"),
            shutil.which("tesseract"),
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
        for path in candidates:
            if path and os.path.isfile(path):
                pytesseract.pytesseract.tesseract_cmd = path
                return path
        return None

    def extract_text(self, file_path: Path) -> OcrResult:
        if not file_path.is_file():
            raise FileNotFoundError(f"File not found: {file_path}")

        ext = file_path.suffix.lower()
        if ext == ".pdf":
            return self._extract_from_pdf(file_path)
        if ext in {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}:
            return self._extract_from_image(file_path)
        raise ValueError(f"Unsupported OCR file format '{ext}'. Upload PNG, JPG, or PDF.")

    def _extract_from_image(self, image_path: Path) -> OcrResult:
        try:
            with Image.open(image_path) as img:
                rgb = img.convert("RGB")
                rgb.load()
        except (UnidentifiedImageError, OSError) as exc:
            raise ValueError(f"Unreadable or corrupted image file: {exc}") from exc

        tess_path = self._configure_tesseract()
        if not tess_path:
            raise RuntimeError(
                "Tesseract OCR is not installed on this system. Install Tesseract-OCR to extract text from images."
            )

        import pytesseract  # type: ignore

        try:
            available_langs = pytesseract.get_languages(config="")
            lang_arg = "eng+tam" if "tam" in available_langs else "eng"
        except Exception:
            lang_arg = "eng"

        try:
            extracted = (pytesseract.image_to_string(rgb, lang=lang_arg) or "").strip()
        except Exception as exc:
            raise RuntimeError(f"Tesseract OCR failed to read image: {exc}") from exc

        if not extracted:
            raise ValueError("Document was processed, but no readable text could be detected.")

        return OcrResult(text=extracted, backend=f"tesseract ({lang_arg})", pages_processed=1)

    def _extract_from_pdf(self, pdf_path: Path) -> OcrResult:
        # 1. Try direct embedded text extraction via pypdf
        extracted_pages: List[str] = []
        page_count = 0
        try:
            from pypdf import PdfReader  # type: ignore

            reader = PdfReader(str(pdf_path))
            page_count = len(reader.pages)
            for page in reader.pages[:10]:
                txt = (page.extract_text() or "").strip()
                if txt:
                    extracted_pages.append(txt)
        except ImportError:
            pass
        except Exception as exc:
            raise ValueError(f"Unreadable or corrupted PDF file: {exc}") from exc

        if extracted_pages:
            return OcrResult(
                text="\n".join(extracted_pages).strip(),
                backend="pypdf-text",
                pages_processed=page_count or len(extracted_pages),
            )

        # 2. Fallback to scanned PDF rendering + Tesseract OCR if pdf2image is available
        tess_path = self._configure_tesseract()
        if not tess_path:
            raise RuntimeError(
                "PDF contains no embedded text and Tesseract OCR is not installed for scanned PDF OCR."
            )

        try:
            from pdf2image import convert_from_path  # type: ignore
            import pytesseract  # type: ignore

            images = convert_from_path(str(pdf_path), first_page=1, last_page=5)
            ocr_texts = [pytesseract.image_to_string(im).strip() for im in images]
            combined = "\n".join(t for t in ocr_texts if t).strip()
            if not combined:
                raise ValueError("Scanned PDF produced no readable text.")
            return OcrResult(text=combined, backend="pdf2image+tesseract", pages_processed=len(images))
        except ImportError as exc:
            raise RuntimeError(
                "Scanned PDF OCR requires pdf2image + poppler + Tesseract OCR."
            ) from exc
        except Exception as exc:
            raise ValueError(f"Could not extract text from PDF: {exc}") from exc
