import os
import sys

def load_env():
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    parts = line.split("=", 1)
                    key = parts[0].strip()
                    val = parts[1].strip().strip('"').strip("'")
                    os.environ[key] = val

load_env()

import datetime
import logging
import re
import sqlite3
import tempfile
from functools import lru_cache
# Add parent directory and backend directories to path
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)
sys.path.insert(0, os.path.join(parent_dir, 'backend'))

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import database
from dynamic_pdf_generator import generate_dynamic_pdf
from agent_parser import parse_pdf_to_template

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Uploads are streamed to disk in chunks rather than buffered whole in memory.
UPLOAD_CHUNK_SIZE = 1024 * 1024

app = FastAPI(
    title="Document PDF Generator API (Dynamic)",
    description="Dynamic database-driven PDF generator API using ReportLab and SQLite.",
    version="2.0.0"
)

# Allow CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
def startup_event():
    database.init_db()

def remove_temp_file(path: str):
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception as e:
        logger.warning("Error removing temporary file %s: %s", path, e)

def re_safe_filename(name: str) -> str:
    cleaned = re.sub(r'[^\w\s-]', '', name).strip()
    return re.sub(r'[-\s]+', '_', cleaned)


# ----------------------------------------------------
# Dynamic payload validation
# ----------------------------------------------------
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@lru_cache(maxsize=512)
def _compiled_pattern(pattern: str):
    """Compiles (and caches) a schema-supplied regex. Returns None if it is invalid."""
    try:
        return re.compile(pattern)
    except re.error as e:
        logger.warning("Ignoring invalid pattern %r in template schema: %s", pattern, e)
        return None


def _is_blank(value) -> bool:
    return (
        value is None
        or (isinstance(value, str) and not value.strip())
        or (isinstance(value, (list, dict)) and not value)
    )


def _validate_scalar(spec: dict, value, where: str, errors: list):
    """Type- and pattern-checks a single scalar value against its field/column spec."""
    label = spec.get("label") or spec.get("name")
    field_type = spec.get("type", "string")

    if isinstance(value, (list, dict)):
        errors.append(f"{where}'{label}' must be a single value")
        return

    if field_type == "number":
        try:
            float(value)
        except (TypeError, ValueError):
            errors.append(f"{where}'{label}' must be a number")
            return
    elif field_type == "date":
        text = str(value).strip()
        valid = bool(_ISO_DATE.match(text))
        if valid:
            try:
                datetime.date.fromisoformat(text)
            except ValueError:
                valid = False
        if not valid:
            errors.append(f"{where}'{label}' must be a valid date (YYYY-MM-DD)")
            return

    pattern = spec.get("pattern")
    if pattern:
        compiled = _compiled_pattern(pattern)
        if compiled is not None and not compiled.match(str(value)):
            errors.append(f"{where}'{label}' format is invalid")


def validate_dynamic_payload(schema: dict, data: dict):
    errors = []
    fields = schema.get("fields", [])
    for field in fields:
        name = field.get("name")
        field_type = field.get("type")
        required = field.get("required", False)
        label = field.get("label", name)

        value = data.get(name)

        # Check presence
        if required and _is_blank(value):
            errors.append(f"Field '{label}' is required")
            continue

        if value is None:
            continue

        # Check type specific validations
        if field_type == "table":
            if not isinstance(value, list):
                errors.append(f"Field '{name}' must be a list (table)")
                continue
            columns = field.get("columns", [])
            for row_idx, row in enumerate(value):
                if not isinstance(row, dict):
                    errors.append(f"Row {row_idx + 1} of '{label}' must be an object")
                    continue
                for col in columns:
                    col_name = col.get("name")
                    col_val = row.get(col_name)
                    where = f"Row {row_idx + 1} column "

                    if col.get("required", False) and _is_blank(col_val):
                        errors.append(
                            f"Row {row_idx + 1} column '{col.get('label', col_name)}' is required"
                        )
                        continue

                    if col_val is not None and not _is_blank(col_val):
                        _validate_scalar(col, col_val, where, errors)
        else:
            # Scalar fields were previously accepted unchecked: type, date format
            # and pattern constraints are enforced here too.
            if not _is_blank(value):
                _validate_scalar(field, value, "Field ", errors)

    if errors:
        raise ValueError("; ".join(errors))

@app.get("/")
def read_root():
    return {
        "status": "online",
        "message": "Dynamic Document PDF Generator API is active.",
        "endpoints": {
            "/api/templates": "GET - List all templates",
            "/api/templates/{id}": "GET - Fetch specific template and schema",
            "/api/templates/parse": "POST - Upload PDF and propose fields schema using LLM",
            "/api/templates": "POST - Create a new template",
            "/api/templates/{id}/generate": "POST - Dynamic PDF generation"
        }
    }

@app.get("/api/templates")
def get_templates():
    return database.list_templates()

@app.get("/api/templates/{template_id}")
def get_template(template_id: int):
    template = database.get_template(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return template

class CreateTemplateRequest(BaseModel):
    name: str
    fields_schema: dict
    layout_template: dict

@app.post("/api/templates")
def create_template(req: CreateTemplateRequest):
    try:
        new_id = database.create_template(req.name, req.fields_schema, req.layout_template)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail=f"Template with name '{req.name}' already exists.")
    except Exception as e:
        logger.exception("Failed to create template %r", req.name)
        raise HTTPException(status_code=500, detail=str(e))
    return {"status": "success", "id": new_id, "message": "Template created successfully"}

@app.delete("/api/templates/{template_id}")
def delete_template(template_id: int):
    try:
        deleted = database.delete_template(template_id)
    except Exception as e:
        logger.exception("Failed to delete template %s", template_id)
        raise HTTPException(status_code=500, detail=str(e))

    # Raised outside the try/except so a missing template stays a 404 instead of
    # being swallowed and re-reported as a 500.
    if not deleted:
        raise HTTPException(status_code=404, detail="Template not found")

    return {"status": "success", "message": "Template deleted successfully"}

@app.post("/api/templates/parse")
async def post_parse_template(file: UploadFile = File(...), name: str = Form(...)):
    temp_path = None
    try:
        # Stream the upload to a temp file instead of reading it all into memory
        temp_fd, temp_path = tempfile.mkstemp(suffix=".pdf")
        with os.fdopen(temp_fd, "wb") as f:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                f.write(chunk)

        # Parse PDF to schema and layout using agent
        return await parse_pdf_to_template(temp_path, name)
    except Exception as e:
        logger.exception("Failed to parse uploaded template %r", name)
        raise HTTPException(status_code=500, detail=f"Failed to parse template: {str(e)}")
    finally:
        if temp_path:
            remove_temp_file(temp_path)

@app.post("/api/templates/{template_id}/generate", response_class=FileResponse)
def post_generate_dynamic_pdf_endpoint(template_id: int, data: dict, background_tasks: BackgroundTasks):
    template = database.get_template(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    temp_path = None
    try:
        # Validate input against schema
        validate_dynamic_payload(template["fields_schema"], data)

        # Create a temporary file path for ReportLab output
        temp_fd, temp_path = tempfile.mkstemp(suffix=".pdf")
        os.close(temp_fd)

        # Generate the PDF
        generate_dynamic_pdf(template["layout_template"], data, temp_path)

        # Schedule the temporary file removal in background
        background_tasks.add_task(remove_temp_file, temp_path)

        safe_name = re_safe_filename(template["name"])
        return FileResponse(
            path=temp_path,
            filename=f"{safe_name}_document.pdf",
            media_type="application/pdf"
        )
    except ValueError as val_err:
        if temp_path:
            remove_temp_file(temp_path)
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as e:
        if temp_path:
            remove_temp_file(temp_path)
        logger.exception("Failed to generate PDF for template %s", template_id)
        raise HTTPException(status_code=500, detail=f"Failed to generate dynamic PDF: {str(e)}")

# Legacy fallback endpoints for direct REST API integrations
def _resolve_seeded_template_id(name: str) -> int:
    template_id = database.get_template_id_by_name(name)
    if template_id is None:
        # Seed if not already run
        database.init_db()
        template_id = database.get_template_id_by_name(name)
    if template_id is None:
        raise HTTPException(status_code=404, detail=f"Default {name} template not found in database.")
    return template_id

@app.post("/api/generate/list-of-directors", response_class=FileResponse)
def legacy_generate_directors(data: dict, background_tasks: BackgroundTasks):
    template_id = _resolve_seeded_template_id("List of Directors")
    return post_generate_dynamic_pdf_endpoint(template_id, data, background_tasks)

@app.post("/api/generate/form-48", response_class=FileResponse)
def legacy_generate_form_48(data: dict, background_tasks: BackgroundTasks):
    template_id = _resolve_seeded_template_id("Form 48 Agent Authorisation")
    return post_generate_dynamic_pdf_endpoint(template_id, data, background_tasks)
