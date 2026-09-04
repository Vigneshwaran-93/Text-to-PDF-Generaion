"""Parser contract: model configuration, JSON extraction and response validation."""

import asyncio

import pytest
from pydantic import ValidationError

import agent_parser


VALID_RESPONSE = {
    "name": "Sample",
    "fields_schema": {
        "fields": [
            {"name": "company_name", "type": "string", "label": "Company", "required": True},
            {
                "name": "directors",
                "type": "table",
                "label": "Directors",
                "columns": [{"name": "din", "type": "string", "label": "DIN", "pattern": "^[0-9]{8}$"}],
            },
        ]
    },
    "layout_template": {"elements": [{"type": "paragraph", "text": "{{ company_name }}"}]},
}


def test_model_name_defaults_and_is_configurable(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert agent_parser.get_model_name() == agent_parser.DEFAULT_MODEL

    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-pro")
    assert agent_parser.get_model_name() == "gemini-2.5-pro"


def test_timeout_falls_back_on_garbage(monkeypatch):
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "not-a-number")
    assert agent_parser.get_timeout_ms() == agent_parser.DEFAULT_TIMEOUT_MS

    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "5000")
    assert agent_parser.get_timeout_ms() == 5000


def test_extract_json_plain():
    assert agent_parser._extract_json('{"a": 1}') == {"a": 1}


def test_extract_json_strips_markdown_fence():
    assert agent_parser._extract_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_extract_json_recovers_from_surrounding_prose():
    assert agent_parser._extract_json('Sure!\n{"a": 1}\nHope that helps.') == {"a": 1}


def test_extract_json_rejects_non_json():
    with pytest.raises(ValueError):
        agent_parser._extract_json("I cannot do that.")


def test_valid_response_passes_the_contract():
    parsed = agent_parser.ParsedTemplate.model_validate(VALID_RESPONSE)
    assert parsed.name == "Sample"
    assert [f.name for f in parsed.fields_schema.fields] == ["company_name", "directors"]
    # extra keys such as "pattern" are preserved for the form renderer
    assert parsed.fields_schema.fields[1].columns[0].pattern == "^[0-9]{8}$"


def test_response_missing_layout_is_rejected():
    broken = {k: v for k, v in VALID_RESPONSE.items() if k != "layout_template"}
    with pytest.raises(ValidationError):
        agent_parser.ParsedTemplate.model_validate(broken)


def test_response_with_unusable_fields_is_rejected():
    broken = {
        "name": "Sample",
        "fields_schema": {"fields": [{"label": "no name or type"}]},
        "layout_template": {"elements": []},
    }
    with pytest.raises(ValidationError):
        agent_parser.ParsedTemplate.model_validate(broken)


def test_parse_requires_an_existing_file():
    with pytest.raises(FileNotFoundError):
        asyncio.run(agent_parser.parse_pdf_to_template("does-not-exist.pdf", "X"))


def test_parse_requires_an_api_key(monkeypatch, tmp_path):
    pdf = tmp_path / "empty.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        asyncio.run(agent_parser.parse_pdf_to_template(str(pdf), "X"))
