import os
import re
import datetime
from jinja2.sandbox import SandboxedEnvironment
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

# Global stylesheet cache
styles = getSampleStyleSheet()

def format_date_long(value):
    if re.match(r"^\d{4}-\d{2}-\d{2}$", str(value)):
        try:
            dt = datetime.datetime.strptime(str(value), "%Y-%m-%d")
            day = dt.day
            suffix = "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
            return f"{day}{suffix} {dt.strftime('%B')}, {dt.year}"
        except Exception:
            pass
    return value

def format_date_slash(value):
    if re.match(r"^\d{4}-\d{2}-\d{2}$", str(value)):
        try:
            dt = datetime.datetime.strptime(str(value), "%Y-%m-%d")
            return dt.strftime("%d/%m/%Y")
        except Exception:
            pass
    return value

# ReportLab parses Paragraph text as a small XML dialect, so raw "&", "<" and ">"
# coming from user data would abort the build. Layout-authored markup (<b>, <br/>)
# must survive, so data values and layout strings are sanitised differently.
_ALLOWED_MARKUP_TAGS = (
    "b", "i", "u", "strong", "em", "br", "font", "para", "super", "sub",
    "sup", "strike", "span", "a", "link", "greek", "onDraw", "seq", "seqreset",
)
_BARE_AMPERSAND = re.compile(r"&(?!#\d+;|#x[0-9A-Fa-f]+;|[A-Za-z][A-Za-z0-9]*;)")
_STRAY_LT = re.compile(
    r"<(?!/?(?:" + "|".join(_ALLOWED_MARKUP_TAGS) + r")\b)", re.IGNORECASE
)


def escape_pdf_value(value) -> str:
    """Fully escapes a data value so ReportLab renders it as literal text."""
    if value is None:
        return ""
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def sanitize_markup(text) -> str:
    """Escapes only what ReportLab would choke on, keeping legitimate markup tags."""
    if text is None:
        return ""
    return _STRAY_LT.sub("&lt;", _BARE_AMPERSAND.sub("&amp;", str(text)))


# Shared Jinja2 environment configured with custom date filters.
# Sandboxed: layout_template strings come from API clients and from the LLM
# parser, so they must not reach Python attributes or builtins.
# finalize escapes every interpolated value; Jinja does not pass literal template
# text through finalize, so layout markup such as "<b>Date:</b>" is preserved.
env = SandboxedEnvironment(finalize=escape_pdf_value)
env.filters['format_date_long'] = format_date_long
env.filters['format_date_slash'] = format_date_slash

# A single-brace placeholder: "{name}" or "{name | filter}". The lookarounds skip
# doubled braces so "{{ name }}" is left for Jinja to handle.
_SINGLE_BRACE = re.compile(
    r"(?<!\{)\{(?!\{)\s*([A-Za-z_][A-Za-z0-9_]*)"
    r"((?:\s*\|\s*[A-Za-z_][A-Za-z0-9_]*)*)\s*\}(?!\})"
)


def _expand_single_braces(template_str: str, data: dict) -> str:
    """
    Upgrades "{field}" to "{{ field }}" only when `field` is a real data key.
    Anything else (document text such as "{sic}" or "{1}") stays literal instead
    of being silently swallowed as an undefined Jinja variable.
    """
    def replace(match):
        name, filters = match.group(1), match.group(2)
        if name not in data:
            return match.group(0)
        return "{{ " + name + filters + " }}"

    return _SINGLE_BRACE.sub(replace, template_str)

def render_template_string(template_str: str, data: dict) -> str:
    """
    Renders a layout-authored string using Jinja2 and the custom date filters.
    Supports both single curly brace variables {var} and double curly braces {{var}}.
    """
    if not template_str or not isinstance(template_str, str):
        return ""
    
    processed_str = _expand_single_braces(template_str, data)
    
    t = env.from_string(processed_str)
    return t.render(**data)

def get_paragraph_style(style_config: dict) -> ParagraphStyle:
    """
    Dynamically creates or retrieves a ParagraphStyle.
    """
    # Create a unique key from the configuration
    style_hash = hash(frozenset((k, str(v)) for k, v in style_config.items()))
    style_name = f"DynamicStyle_{abs(style_hash)}"
    
    if style_name in styles:
        return styles[style_name]
        
    parent = styles['Normal']
    fontName = style_config.get("fontName", "Helvetica")
    fontSize = style_config.get("fontSize", 10)
    leading = style_config.get("leading", fontSize + 4)
    spaceBefore = style_config.get("spaceBefore", 0)
    spaceAfter = style_config.get("spaceAfter", 0)
    
    alignment_map = {
        "left": 0,
        "center": 1,
        "right": 2,
        "justify": 4
    }
    alignment = alignment_map.get(style_config.get("alignment", "left"), 0)
    
    textColor_str = style_config.get("textColor", None)
    textColor = colors.black
    if textColor_str:
        try:
            textColor = colors.HexColor(textColor_str)
        except Exception:
            pass
            
    p_style = ParagraphStyle(
        style_name,
        parent=parent,
        fontName=fontName,
        fontSize=fontSize,
        leading=leading,
        alignment=alignment,
        spaceBefore=spaceBefore,
        spaceAfter=spaceAfter,
        textColor=textColor
    )
    styles.add(p_style)
    return p_style

def compile_element(elem: dict, data: dict, story: list):
    """
    Compiles a dynamic layout element definition into a ReportLab flowable and appends it to the story.
    """
    elem_type = elem.get("type")
    
    if elem_type == "paragraph":
        text_template = elem.get("text", "")
        rendered_text = render_template_string(text_template, data)
        style = get_paragraph_style(elem.get("style", {}))
        story.append(Paragraph(rendered_text, style))
        
    elif elem_type == "spacer":
        height = elem.get("height", 10)
        story.append(Spacer(1, height))
        
    elif elem_type == "columns":
        col_flowables = []
        for col_elements in elem.get("cols", []):
            col_story = []
            for child in col_elements:
                compile_element(child, data, col_story)
            # Empty column needs a placeholder or Spacer to prevent rendering issues in ReportLab
            if not col_story:
                col_story.append(Spacer(1, 1))
            col_flowables.append(col_story)
            
        t = Table([col_flowables], colWidths=elem.get("colWidths"))
        t.setStyle(TableStyle([
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ('BOTTOMPADDING', (0,0), (-1,-1), 0),
            ('TOPPADDING', (0,0), (-1,-1), 0),
            ('LEFTPADDING', (0,0), (-1,-1), 0),
            ('RIGHTPADDING', (0,0), (-1,-1), 0),
        ]))
        story.append(t)
        
    elif elem_type == "table":
        headers = elem.get("headers", [])
        col_widths = elem.get("colWidths", [])
        data_key = elem.get("data_key", "")
        columns = elem.get("columns", [])
        table_style_config = elem.get("style", {})
        
        # Header styles
        header_bg = table_style_config.get("headerBackground", "#2C3E50")
        grid_color = table_style_config.get("gridColor", "#BDC3C7")
        row_bgs = table_style_config.get("rowBackgrounds", ["#FFFFFF", "#F8F9F9"])
        
        header_p_style = get_paragraph_style({
            "fontName": "Helvetica-Bold",
            "fontSize": 10,
            "leading": 12,
            "textColor": "#FFFFFF"
        })
        
        cell_p_style = get_paragraph_style({
            "fontName": "Helvetica",
            "fontSize": 9,
            "leading": 12
        })
        
        # Build headers row
        table_data = [[Paragraph(sanitize_markup(h), header_p_style) for h in headers]]
        
        # Build rows from data key
        rows_data = data.get(data_key, [])
        for row_item in rows_data:
            row_cells = []
            for col_name in columns:
                val = row_item.get(col_name, "")
                row_cells.append(Paragraph(escape_pdf_value(val), cell_p_style))
            table_data.append(row_cells)
            
        t = Table(table_data, colWidths=col_widths)
        t_style = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(header_bg)),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('TOPPADDING', (0, 0), (-1, 0), 8),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
            ('TOPPADDING', (0, 1), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor(grid_color)),
        ]
        
        # Apply alternating row colors
        if len(row_bgs) == 1:
            t_style.append(('BACKGROUND', (0, 1), (-1, -1), colors.HexColor(row_bgs[0])))
        elif len(row_bgs) >= 2:
            t_style.append(('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor(bg) for bg in row_bgs]))
            
        t.setStyle(TableStyle(t_style))
        story.append(t)
        
    elif elem_type == "signatory_grid":
        data_key = elem.get("data_key", "")
        text_template = elem.get("text_template", "")
        col_widths = elem.get("colWidths", [252, 252])
        
        signatories = data.get(data_key, [])
        sig_paragraphs = []
        
        body_style = get_paragraph_style({
            "fontName": "Helvetica",
            "fontSize": 10,
            "leading": 14,
            "spaceAfter": 10
        })
        
        for sig in signatories:
            # Combine global data with local signatory fields for string substitution
            context = {**data, **sig}
            rendered_sig = render_template_string(text_template, context)
            sig_paragraphs.append(Paragraph(rendered_sig, body_style))
            
        sig_table_data = []
        for idx in range(0, len(sig_paragraphs), 2):
            row = sig_paragraphs[idx:idx+2]
            if len(row) == 1:
                row.append("") # Pad column to maintain structure
            sig_table_data.append(row)
            
        if sig_table_data:
            sig_table = Table(sig_table_data, colWidths=col_widths)
            sig_table.setStyle(TableStyle([
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
                ('TOPPADDING', (0, 0), (-1, -1), 10),
                ('LEFTPADDING', (0, 0), (-1, -1), 0),
                ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ]))
            story.append(KeepTogether(sig_table))

def generate_dynamic_pdf(layout_config: dict, data: dict, output_path: str):
    """
    Core entrypoint for parsing a JSON layout configuration and generating a PDF from payload data.
    """
    doc = SimpleDocTemplate(
        output_path, 
        pagesize=letter,
        rightMargin=54, 
        leftMargin=54,
        topMargin=54, 
        bottomMargin=54
    )
    story = []
    
    # Process elements in order
    for elem in layout_config.get("elements", []):
        compile_element(elem, data, story)
        
    doc.build(story)
