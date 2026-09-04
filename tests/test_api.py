"""Endpoint behaviour: template CRUD, payload validation and PDF generation."""


def test_root_reports_online(client):
    body = client.get("/").json()
    assert body["status"] == "online"


def test_default_templates_are_seeded(client):
    names = {t["name"] for t in client.get("/api/templates").json()}
    assert {"List of Directors", "Form 48 Agent Authorisation"} <= names


def test_get_template_returns_parsed_schema(client, directors_template_id):
    body = client.get(f"/api/templates/{directors_template_id}").json()
    assert isinstance(body["fields_schema"], dict)
    assert isinstance(body["layout_template"]["elements"], list)


def test_get_unknown_template_is_404(client):
    assert client.get("/api/templates/999999").status_code == 404


def test_delete_unknown_template_is_404_not_500(client):
    response = client.delete("/api/templates/999999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Template not found"


def test_create_delete_roundtrip_invalidates_cache(client):
    template = {
        "name": "Roundtrip Template",
        "fields_schema": {"fields": [{"name": "title", "type": "string", "label": "Title"}]},
        "layout_template": {"elements": [{"type": "paragraph", "text": "{{ title }}"}]},
    }
    created = client.post("/api/templates", json=template)
    assert created.status_code == 200
    template_id = created.json()["id"]

    # Populate the schema cache, then ensure the delete clears it.
    assert client.get(f"/api/templates/{template_id}").status_code == 200
    assert client.delete(f"/api/templates/{template_id}").status_code == 200
    assert client.get(f"/api/templates/{template_id}").status_code == 404


def test_duplicate_template_name_is_400(client):
    template = {
        "name": "Duplicate Template",
        "fields_schema": {"fields": []},
        "layout_template": {"elements": []},
    }
    assert client.post("/api/templates", json=template).status_code == 200
    conflict = client.post("/api/templates", json=template)
    assert conflict.status_code == 400
    assert "already exists" in conflict.json()["detail"]


def test_generate_returns_pdf(client, directors_template_id, directors_payload):
    response = client.post(
        f"/api/templates/{directors_template_id}/generate", json=directors_payload
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_generate_accepts_xml_special_characters(client, directors_template_id, directors_payload):
    """Ampersands and angle brackets used to abort the ReportLab build."""
    directors_payload["company_name"] = "Smith & Sons <Holdings> Ltd"
    directors_payload["directors"][0]["name"] = "A & B Nair"
    directors_payload["signatories"][0]["name"] = "A & B Nair"

    response = client.post(
        f"/api/templates/{directors_template_id}/generate", json=directors_payload
    )
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def test_missing_required_field_is_400(client, directors_template_id, directors_payload):
    directors_payload["company_name"] = "   "
    response = client.post(
        f"/api/templates/{directors_template_id}/generate", json=directors_payload
    )
    assert response.status_code == 400
    assert "Company Name" in response.json()["detail"]


def test_invalid_scalar_date_is_400(client, directors_template_id, directors_payload):
    directors_payload["date"] = "04-09-2026"
    response = client.post(
        f"/api/templates/{directors_template_id}/generate", json=directors_payload
    )
    assert response.status_code == 400
    assert "valid date" in response.json()["detail"]


def test_impossible_scalar_date_is_400(client, directors_template_id, directors_payload):
    directors_payload["date"] = "2026-02-31"
    response = client.post(
        f"/api/templates/{directors_template_id}/generate", json=directors_payload
    )
    assert response.status_code == 400


def test_column_pattern_is_enforced(client, directors_template_id, directors_payload):
    directors_payload["directors"][0]["din"] = "12"
    response = client.post(
        f"/api/templates/{directors_template_id}/generate", json=directors_payload
    )
    assert response.status_code == 400
    assert "DIN" in response.json()["detail"]


def test_table_field_must_be_a_list(client, directors_template_id, directors_payload):
    directors_payload["directors"] = {"not": "a list"}
    response = client.post(
        f"/api/templates/{directors_template_id}/generate", json=directors_payload
    )
    assert response.status_code == 400


def test_generate_for_unknown_template_is_404(client, directors_payload):
    response = client.post("/api/templates/999999/generate", json=directors_payload)
    assert response.status_code == 404


def test_legacy_directors_endpoint_still_serves_pdf(client, directors_payload):
    response = client.post("/api/generate/list-of-directors", json=directors_payload)
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def test_legacy_form_48_endpoint_still_serves_pdf(client):
    payload = {
        "applicant_name": "Sivakrishnan",
        "applicant_address": "Dhanamal Street",
        "agent_name": "Vanchinathan",
        "agent_qualification": "Advocate",
        "agent_office": "Indiafilings",
        "date": "2026-09-04",
        "signatory_name": "Sivakrishnan",
        "trademark_registry": "Trademark Registry, Chennai",
    }
    response = client.post("/api/generate/form-48", json=payload)
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
