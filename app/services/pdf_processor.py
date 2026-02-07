"""
Memoria — PDF Processing Service
Extracts structured text and images from PDF documents using PyMuPDF.
"""

import io
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

import fitz  # PyMuPDF
import pdfplumber

logger = logging.getLogger(__name__)


@dataclass
class ContentNode:
    """A single content element extracted from the PDF."""

    type: str  # "heading", "paragraph", "image", "table", "list"
    content: str  # text content or image description placeholder
    level: int = 0  # heading level (1-6)
    page: int = 0
    position: float = 0.0  # y-position on page for ordering
    font_size: float = 0.0
    is_bold: bool = False
    is_italic: bool = False


@dataclass
class ExtractedImage:
    """An image extracted from the PDF."""

    data: bytes
    ext: str  # "png", "jpeg", etc.
    page: int
    position: float  # y-position on the page
    width: int = 0
    height: int = 0
    xref: int = 0


@dataclass
class PDFExtractionResult:
    """Complete extraction result from a PDF."""

    nodes: list[ContentNode] = field(default_factory=list)
    images: list[ExtractedImage] = field(default_factory=list)
    raw_text: str = ""
    page_count: int = 0
    metadata: dict = field(default_factory=dict)


def extract_pdf(file_bytes: bytes) -> PDFExtractionResult:
    """
    Main extraction pipeline.
    Returns structured content nodes + extracted images.
    """
    result = PDFExtractionResult()

    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as e:
        logger.error("Failed to open PDF: %s", e)
        raise ValueError(f"Cannot open PDF: {e}") from e

    result.page_count = len(doc)
    result.metadata = doc.metadata or {}

    # Collect font-size statistics for heading detection
    all_font_sizes = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        page_dict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)

        for block in page_dict.get("blocks", []):
            if block["type"] == 0:  # text block
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        size = span.get("size", 12)
                        if span.get("text", "").strip():
                            all_font_sizes.append(size)

    # Determine heading thresholds from font size distribution
    heading_thresholds = _compute_heading_thresholds(all_font_sizes)

    # Second pass: build content nodes
    for page_num in range(len(doc)):
        page = doc[page_num]
        page_dict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)

        for block in page_dict.get("blocks", []):
            if block["type"] == 0:  # text block
                _process_text_block(
                    block, page_num, heading_thresholds, result
                )
            elif block["type"] == 1:  # image block
                # Image blocks reference embedded images
                pass  # We extract images separately below

        # Extract images from this page
        _extract_page_images(doc, page, page_num, result)

    # Collect raw text
    result.raw_text = "\n".join(
        node.content
        for node in result.nodes
        if node.type in ("heading", "paragraph", "list")
    )

    # Extract tables using pdfplumber
    _extract_tables(file_bytes, result)

    doc.close()

    # Sort nodes by page and position
    result.nodes.sort(key=lambda n: (n.page, n.position))

    logger.info(
        "PDF extracted: %d pages, %d content nodes, %d images",
        result.page_count,
        len(result.nodes),
        len(result.images),
    )

    return result


def _compute_heading_thresholds(font_sizes: list[float]) -> dict:
    """Determine which font sizes map to heading levels."""
    if not font_sizes:
        return {"h1": 999, "h2": 999, "h3": 999, "body": 12}

    unique_sizes = sorted(set(font_sizes), reverse=True)

    # Most common size is body text
    from collections import Counter

    counter = Counter(font_sizes)
    body_size = counter.most_common(1)[0][0]

    # Sizes larger than body are headings
    larger = [s for s in unique_sizes if s > body_size + 1]

    thresholds = {"body": body_size}
    if len(larger) >= 3:
        thresholds["h1"] = larger[0]
        thresholds["h2"] = larger[1]
        thresholds["h3"] = larger[2]
    elif len(larger) == 2:
        thresholds["h1"] = larger[0]
        thresholds["h2"] = larger[1]
        thresholds["h3"] = larger[1] - 0.1
    elif len(larger) == 1:
        thresholds["h1"] = larger[0]
        thresholds["h2"] = larger[0] - 0.1
        thresholds["h3"] = larger[0] - 0.2
    else:
        thresholds["h1"] = body_size + 10
        thresholds["h2"] = body_size + 6
        thresholds["h3"] = body_size + 3

    return thresholds


def _process_text_block(
    block: dict,
    page_num: int,
    thresholds: dict,
    result: PDFExtractionResult,
):
    """Convert a PyMuPDF text block into content nodes."""
    lines_text = []
    max_font_size = 0.0
    is_bold = False
    is_italic = False
    y_pos = block.get("bbox", [0, 0, 0, 0])[1]

    for line in block.get("lines", []):
        line_parts = []
        for span in line.get("spans", []):
            text = span.get("text", "")
            if text.strip():
                line_parts.append(text)
                size = span.get("size", 12)
                max_font_size = max(max_font_size, size)
                flags = span.get("flags", 0)
                if flags & 2 ** 4:  # bold
                    is_bold = True
                if flags & 2 ** 1:  # italic
                    is_italic = True
        if line_parts:
            lines_text.append("".join(line_parts))

    if not lines_text:
        return

    full_text = "\n".join(lines_text).strip()
    if not full_text:
        return

    # Classify node type
    node_type = "paragraph"
    level = 0

    if max_font_size >= thresholds.get("h1", 999):
        node_type = "heading"
        level = 1
    elif max_font_size >= thresholds.get("h2", 999):
        node_type = "heading"
        level = 2
    elif max_font_size >= thresholds.get("h3", 999):
        node_type = "heading"
        level = 3

    # Detect list items
    if re.match(r"^[\s]*[•●○▪▸►\-\*]\s+", full_text):
        node_type = "list"
    elif re.match(r"^[\s]*\d+[\.\)]\s+", full_text):
        node_type = "list"

    result.nodes.append(
        ContentNode(
            type=node_type,
            content=full_text,
            level=level,
            page=page_num,
            position=y_pos,
            font_size=max_font_size,
            is_bold=is_bold,
            is_italic=is_italic,
        )
    )


def _extract_page_images(
    doc: fitz.Document,
    page: fitz.Page,
    page_num: int,
    result: PDFExtractionResult,
):
    """Extract embedded images from a PDF page."""
    image_list = page.get_images(full=True)

    for img_index, img_info in enumerate(image_list):
        xref = img_info[0]
        try:
            base_image = doc.extract_image(xref)
            if not base_image:
                continue

            image_data = base_image["image"]
            ext = base_image.get("ext", "png")
            width = base_image.get("width", 0)
            height = base_image.get("height", 0)

            # Skip tiny images (likely icons/artifacts)
            if width < 50 or height < 50:
                continue

            # Approximate y-position: use image index as proxy
            y_pos = img_index * 100.0

            # Try to get actual position from image bboxes on page
            img_rects = page.get_image_rects(xref)
            if img_rects:
                y_pos = img_rects[0].y0

            result.images.append(
                ExtractedImage(
                    data=image_data,
                    ext=ext,
                    page=page_num,
                    position=y_pos,
                    width=width,
                    height=height,
                    xref=xref,
                )
            )

            # Add a placeholder node for the image's position
            result.nodes.append(
                ContentNode(
                    type="image",
                    content=f"[IMAGE:{page_num}:{img_index}]",
                    page=page_num,
                    position=y_pos,
                )
            )

        except Exception as e:
            logger.warning("Failed to extract image xref=%d: %s", xref, e)


def _extract_tables(file_bytes: bytes, result: PDFExtractionResult):
    """Extract tables from the PDF using pdfplumber and add as Markdown."""
    try:
        pdf = pdfplumber.open(io.BytesIO(file_bytes))
    except Exception as e:
        logger.warning("pdfplumber could not open PDF for tables: %s", e)
        return

    for page_num, page in enumerate(pdf.pages):
        tables = page.extract_tables()
        for table in tables:
            if not table or len(table) < 2:
                continue

            md_table = _table_to_markdown(table)
            if md_table:
                result.nodes.append(
                    ContentNode(
                        type="table",
                        content=md_table,
                        page=page_num,
                        position=0,  # Tables don't have precise positions
                    )
                )

    pdf.close()


def _table_to_markdown(table: list[list[Optional[str]]]) -> str:
    """Convert a pdfplumber table to Markdown format."""
    if not table:
        return ""

    # Clean cells
    cleaned = []
    for row in table:
        cleaned.append([cell.strip() if cell else "" for cell in row])

    if not cleaned:
        return ""

    # Build markdown table
    header = cleaned[0]
    lines = ["| " + " | ".join(header) + " |"]
    lines.append("| " + " | ".join("---" for _ in header) + " |")

    for row in cleaned[1:]:
        # Pad or truncate row to match header length
        while len(row) < len(header):
            row.append("")
        lines.append("| " + " | ".join(row[: len(header)]) + " |")

    return "\n".join(lines)
