"""Extract plain text from the report PDFs in data/raw/reports/.

docs/research.md quotes these reports with page numbers, so each PDF gets a
.txt file next to it with "=== page N ===" markers. The .txt files stay in
data/raw/ (git-ignored) because the reports belong to their publishers.

Run:  python code/extract_report_text.py
"""
from pypdf import PdfReader

import config as cfg


def extract(pdf_path):
    reader = PdfReader(pdf_path)
    txt_path = pdf_path.with_suffix(".txt")
    with txt_path.open("w", encoding="utf-8") as f:
        for number, page in enumerate(reader.pages, start=1):
            f.write(f"\n=== page {number} ===\n")
            f.write(page.extract_text() or "")
    return len(reader.pages), txt_path


if __name__ == "__main__":
    for pdf in sorted(cfg.REPORTS_DIR.glob("*.pdf")):
        pages, txt = extract(pdf)
        print(f"{pdf.name}: {pages} pages -> {txt.name} ({txt.stat().st_size:,} bytes)")
