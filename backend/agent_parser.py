import os
import json
import pypdf
import pymupdf as fitz  # PyMuPDF
from google import genai
from google.genai import types

def parse_pdf_to_template(pdf_path: str, template_name: str) -> dict:
    """
    Parses a PDF using pypdf to extract raw text, renders page images using PyMuPDF,
    then prompts Gemini (multimodal) to generate a fields schema and layout template.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found at path: {pdf_path}")

    # 1. Read PDF text
    reader = pypdf.PdfReader(pdf_path)
    full_text = ""
    for page in reader.pages:
        full_text += page.extract_text() or ""
        
    if not full_text.strip():
        raise ValueError("Could not extract any text from the PDF. The file might be scanned, image-only, or empty.")
        
    # 2. Render PDF pages as PNG images for visual layout analysis
    images_bytes = []
    try:
        doc = fitz.open(pdf_path)
        for page_num in range(len(doc)):
            page = doc.load_page(page_num)
            zoom = 2.0  # Render at 2x resolution to ensure clear text and element lines
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat)
            images_bytes.append(pix.tobytes("png"))
        doc.close()
    except Exception as e:
        print(f"Warning: Failed to render PDF pages to images using PyMuPDF: {e}")

    # 3. Call Gemini API
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is not set. Please configure it to enable template parsing.")
        
    # Initialize standard google-genai Client
    client = genai.Client(api_key=api_key)
    
    # 4. Construct multimodal prompt payload
    contents = [
        "You are an expert document designer and PDF template generator.",
        "Your goal is to analyze the raw text and visual page layouts of the provided document template. "
        "You will identify all dynamic inputs (fields, textareas, tables, signatories) and write a "
        "ReportLab layout template description matching the original formatting, alignment, margins, "
        "spacers, and bold/regular font styles as closely as possible.",
        f"\nHere is the raw text extracted from the PDF template:\n---\n{full_text}\n---"
    ]
    
    # Append visual images of pages to content
    for idx, img_bytes in enumerate(images_bytes):
        contents.append(f"\nBelow is the visual page image for Page {idx + 1} of the template:")
        contents.append(
            types.Part.from_bytes(
                data=img_bytes,
                mime_type="image/png",
            )
        )
        
    prompt = f"""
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

Return valid, standard JSON ONLY. Do not wrap in markdown code blocks like ```json.
"""
    contents.append(prompt)

    # Use gemini-2.5-flash as the multimodal model
    response = client.models.generate_content(
        model='gemini-3.5-flash-lite',
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        )
    )
    
    try:
        # Parse the JSON response
        result = json.loads(response.text.strip())
        return result
    except Exception as e:
        print(f"Failed to parse Gemini response as JSON: {response.text}")
        raise ValueError(f"LLM did not return a valid JSON structure: {str(e)}")
