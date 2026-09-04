"""Layout rendering: value escaping, markup preservation, brace handling, sandbox."""

import pytest
from jinja2.exceptions import SecurityError

import dynamic_pdf_generator as gen


def test_escape_pdf_value_escapes_xml_characters():
    assert gen.escape_pdf_value("Smith & Sons <Ltd>") == "Smith &amp; Sons &lt;Ltd&gt;"
    assert gen.escape_pdf_value(None) == ""


def test_sanitize_markup_keeps_tags_but_fixes_bare_ampersand():
    assert gen.sanitize_markup("R&D <b>bold</b>") == "R&amp;D <b>bold</b>"
    assert gen.sanitize_markup("already &amp; escaped") == "already &amp; escaped"
    assert gen.sanitize_markup("<unknown>") == "&lt;unknown>"


def test_interpolated_values_are_escaped():
    rendered = gen.render_template_string("{{ company_name }}", {"company_name": "A & B <C>"})
    assert rendered == "A &amp; B &lt;C&gt;"


def test_layout_markup_is_not_escaped():
    rendered = gen.render_template_string(
        "<b>Date:</b> {{ date | format_date_long }}", {"date": "2026-09-04"}
    )
    assert rendered == "<b>Date:</b> 4th September, 2026"


def test_single_brace_placeholder_is_expanded_for_known_keys():
    rendered = gen.render_template_string("Hello {name}", {"name": "World"})
    assert rendered == "Hello World"


def test_single_brace_literal_is_preserved_for_unknown_keys():
    """Document text such as "{sic}" must not be swallowed as an undefined variable."""
    rendered = gen.render_template_string("Clause {sic} of {name}", {"name": "the Act"})
    assert rendered == "Clause {sic} of the Act"


def test_date_filters():
    assert gen.format_date_long("2026-09-01") == "1st September, 2026"
    assert gen.format_date_long("2026-09-11") == "11th September, 2026"
    assert gen.format_date_slash("2026-09-04") == "04/09/2026"
    assert gen.format_date_slash("not a date") == "not a date"


def test_sandbox_blocks_python_attribute_access():
    with pytest.raises(SecurityError):
        gen.render_template_string("{{ ''.__class__.__mro__ }}", {})


def test_generate_dynamic_pdf_writes_a_pdf(tmp_path):
    layout = {
        "elements": [
            {"type": "paragraph", "text": "{{ company_name }}", "style": {"fontSize": 14}},
            {"type": "spacer", "height": 10},
            {
                "type": "table",
                "headers": ["Sr. No.", "Name & Role"],
                "colWidths": [60, 300],
                "data_key": "directors",
                "columns": ["sr_no", "name"],
            },
            {
                "type": "signatory_grid",
                "data_key": "signatories",
                "text_template": "<b>For {{ company_name }}</b><br/>{{ name }}",
            },
        ]
    }
    data = {
        "company_name": "Smith & Sons <Holdings>",
        "directors": [{"sr_no": 1, "name": "A & B Nair"}],
        "signatories": [{"name": "A & B Nair"}],
    }

    out = tmp_path / "out.pdf"
    gen.generate_dynamic_pdf(layout, data, str(out))

    assert out.read_bytes().startswith(b"%PDF")
