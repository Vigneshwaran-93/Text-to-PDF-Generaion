import asyncio
import json
import logging
import os
import re

import pypdf
import pymupdf as fitz  # PyMuPDF
from google import genai
from google.genai import types
from pydantic import BaseModel, ConfigDict, ValidationError

logger = logging.getLogger(__name__)

# Model id and request budget are configuration, not literals buried in the call.
DEFAULT_MODEL = "gemini-2.5-flash"
DEFAULT_TIMEOUT_MS = 120_000
MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 1.5


def get_model_name() -> str:
    return os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)


def get_timeout_ms() -> int:
    try:
        return int(os.environ.get("GEMINI_TIMEOUT_MS", DEFAULT_TIMEOUT_MS))
    except ValueError:
        return DEFAULT_TIMEOUT_MS


# ----------------------------------------------------
# Response contract
# ----------------------------------------------------
# The layout element tree is recursive and heterogeneous (a "columns" element
# nests arbitrary elements), which Gemini's response_schema cannot express, so
# the response is requested as JSON and then validated against these models.
# A response that does not fit the contract is retried rather than handed to the
# PDF compiler, where it would surface as an opaque 500 at generation time.

class TemplateColumn(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    type: str = "string"
    label: str = ""
    required: bool = False


class TemplateField(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    type: str
    label: str = ""
    required: bool = False
    columns: list[TemplateColumn] | None = None


class FieldsSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    fields: list[TemplateField]


class LayoutTemplate(BaseModel):
    model_config = ConfigDict(extra="allow")

    elements: list[dict]


class ParsedTemplate(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    fields_schema: FieldsSchema
    layout_template: LayoutTemplate


_JSON_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def _extract_json(text: str) -> dict:
    """Parses the model response, tolerating markdown fences and trailing prose."""
    if not text:
        raise ValueError("empty response")

    cleaned = _JSON_FENCE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Fall back to the outermost JSON object in the response.
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("response contained no JSON object")
    return json.loads(cleaned[start:end + 1])


# ----------------------------------------------------
# PDF reading (CPU-bound, run off the event loop)
# ----------------------------------------------------
def _read_pdf_text(pdf_path: str) -> str:
    reader = pypdf.PdfReader(pdf_path)
    return "".join(page.extract_text() or "" for page in reader.pages)


def _render_pdf_images(pdf_path: str) -> list:
    """Renders each page to PNG bytes for visual layout analysis."""
    images_bytes = []
    try:
        doc = fitz.open(pdf_path)
        try:
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                zoom = 2.0  # Render at 2x resolution to ensure clear text and element lines
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat)
                images_bytes.append(pix.tobytes("png"))
        finally:
            doc.close()
    except Exception as e:
        logger.warning("Failed to render PDF pages to images using PyMuPDF: %s", e)
    return images_bytes


def _build_prompt(template_name: str) -> str:
    return f"""
Based on the raw text and visual page layout images above, generate a structured JSON object.

The output JSON must match this schema:
{{
  "name": "{template_name}",
  "fields_schema": {{
    "fields": [
      {{
        "name": "field_identifier",
        "type": "string" | "textarea" | "date" | "number" | "table",
        "label": "User facing field label",
        "required": true | false,
        "placeholder": "Sample placeholder text based on the PDF content",
        "columns": [
          // Only required if type is "table". List of fields for each row:
          {{
            "name": "column_identifier",
            "type": "string" | "number",
            "label": "Column label",
            "required": true,
            "pattern": "regex pattern if needed, e.g. for DIN numbers use ^[0-9]{{8}}$",
            "placeholder": "Sample column value",
            "hidden": false
          }}
        ]
      }}
    ]
  }},
  "layout_template": {{
    "elements": [
      // A sequential list of elements to render top-to-bottom:
      // Types of elements:
      // 1. Paragraph:
      // {{ "type": "paragraph", "text": "Text content with Jinja2 placeholder e.g. {{ company_name }}", "style": {{ "fontName": "Helvetica"|"Helvetica-Bold", "fontSize": int, "leading": int, "alignment": "left"|"center"|"right"|"justify", "spaceAfter": int, "spaceBefore": int, "textColor": "#HexCode" }} }}
      // 2. Spacer:
      // {{ "type": "spacer", "height": int }}
      // 3. Columns (side by side layouts, e.g. for Recipient / To address):
      // {{ "type": "columns", "colWidths": [float, float], "cols": [ [element, element], [element] ] }}
      // 4. Table (dynamic tables like lists of directors):
      // {{ "type": "table", "headers": ["Header1", "Header2"], "colWidths": [float, float], "data_key": "field_identifier_of_table", "columns": ["column_identifier1", "column_identifier2"], "style": {{ "headerBackground": "#2C3E50", "gridColor": "#BDC3C7", "rowBackgrounds": ["#FFFFFF", "#F8F9F9"] }} }}
      // 5. Signatory Grid (special two-column grid at bottom for signatories):
      // {{ "type": "signatory_grid", "data_key": "signatory_field_identifier", "text_template": "Jinja string e.g. <b>For {{ company_name }}</b><br/><br/><br/>{{ name }}<br/>{{ designation }}", "colWidths": [252, 252] }}
    ]
  }}
}}

Formatting Guidelines:
1. Font weights: Carefully look at the PDF images. If a piece of text (like titles or header values) is bold, set `"fontName": "Helvetica-Bold"` in its style. Otherwise use `"Helvetica"`.
2. Alignment: Inspect text positions visually. Set `"alignment": "center"` for centered titles, `"right"` for signature blocks aligned to the right, and `"left"` or `"justify"` for other paragraphs.
3. Spacers: Insert a `"spacer"` element with appropriate height (e.g. 10 to 45) to mimic the visual gaps in the original PDF layout.
4. Width Constraints (To-address): If the PDF has a recipient "To, ..." block, construct a `"columns"` element containing the block on the left column, constrained to exactly 30% width (`colWidths` e.g., `[151.2, 352.8]`).
5. Alternating table colors and styles: If a table has alternating grey backgrounds or specific border styling, configure `"headerBackground"`, `"gridColor"`, and `"rowBackgrounds"` accordingly.
6. Field identifiers: every `name` and column `name` must be a lowercase snake_case identifier (letters, digits and underscores only, never starting with a digit).

Return valid, standard JSON ONLY. Do not wrap in markdown code blocks like ```json.
"""


async def parse_pdf_to_template(pdf_path: str, template_name: str) -> dict:
    """
    Parses a PDF using pypdf to extract raw text, renders page images using PyMuPDF,
    then prompts Gemini (multimodal) to generate a fields schema and layout template.

    The blocking PDF work runs in a worker thread and the model call is awaited, so
    an in-flight parse does not occupy the event loop or a request worker thread.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found at path: {pdf_path}")

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is not set. Please configure it to enable template parsing.")

    # 1. Read PDF text and 2. render page images (both CPU-bound / blocking)
    full_text = await asyncio.to_thread(_read_pdf_text, pdf_path)
    if not full_text.strip():
        raise ValueError("Could not extract any text from the PDF. The file might be scanned, image-only, or empty.")

    images_bytes = await asyncio.to_thread(_render_pdf_images, pdf_path)

    # 3. Construct multimodal prompt payload
    contents = [
        "You are an expert document designer and PDF template generator.",
        "Your goal is to analyze the raw text and visual page layouts of the provided document template. "
        "You will identify all dynamic inputs (fields, textareas, tables, signatories) and write a "
        "ReportLab layout template description matching the original formatting, alignment, margins, "
        "spacers, and bold/regular font styles as closely as possible.",
        f"\nHere is the raw text extracted from the PDF template:\n---\n{full_text}\n---"
    ]

    for idx, img_bytes in enumerate(images_bytes):
        contents.append(f"\nBelow is the visual page image for Page {idx + 1} of the template:")
        contents.append(
            types.Part.from_bytes(
                data=img_bytes,
                mime_type="image/png",
            )
        )

    contents.append(_build_prompt(template_name))

    # 4. Call Gemini, retrying a malformed or off-contract response
    client = genai.Client(api_key=api_key)
    model = get_model_name()
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        http_options=types.HttpOptions(timeout=get_timeout_ms()),
    )

    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        attempt_contents = list(contents)
        if last_error is not None:
            attempt_contents.append(
                "Your previous response was rejected because it did not satisfy the contract: "
                f"{last_error}. Return the corrected JSON object only."
            )

        try:
            response = await client.aio.models.generate_content(
                model=model,
                contents=attempt_contents,
                config=config,
            )
        except Exception as e:
            last_error = f"{type(e).__name__}: {e}"
            logger.warning(
                "Gemini call failed (attempt %d/%d): %s", attempt, MAX_ATTEMPTS, last_error
            )
            if attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"Gemini request failed after {MAX_ATTEMPTS} attempts: {last_error}") from e
            await asyncio.sleep(RETRY_BACKOFF_SECONDS * attempt)
            continue

        try:
            payload = _extract_json(response.text)
            parsed = ParsedTemplate.model_validate(payload)
        except (ValueError, ValidationError) as e:
            last_error = str(e)
            logger.warning(
                "Gemini returned an off-contract template (attempt %d/%d): %s",
                attempt, MAX_ATTEMPTS, last_error,
            )
            if attempt == MAX_ATTEMPTS:
                raise ValueError(
                    f"LLM did not return a valid template structure after {MAX_ATTEMPTS} attempts: {last_error}"
                ) from e
            await asyncio.sleep(RETRY_BACKOFF_SECONDS * attempt)
            continue

        # The requested name wins over whatever the model echoed back.
        result = parsed.model_dump(exclude_none=True)
        result["name"] = template_name
        return result

    raise ValueError(f"Template parsing failed: {last_error}")
