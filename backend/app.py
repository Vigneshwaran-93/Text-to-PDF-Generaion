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

import tempfile
import re
import json
import sqlite3
import traceback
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
        print(f"Error removing temporary file {path}: {e}")

def re_safe_filename(name: str) -> str:
    cleaned = re.sub(r'[^\w\s-]', '', name).strip()
    return re.sub(r'[-\s]+', '_', cleaned)

def validate_dynamic_payload(schema: dict, data: dict):
    errors = []
    fields = schema.get("fields", [])
    for field in fields:
        name = field.get("name")
        field_type = field.get("type")
        required = field.get("required", False)
        
        value = data.get(name)
        
        # Check presence
        if required:
            if value is None or (isinstance(value, str) and not value.strip()) or (isinstance(value, list) and not value):
                errors.append(f"Field '{field.get('label', name)}' is required")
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
                for col in columns:
                    col_name = col.get("name")
                    col_required = col.get("required", False)
                    col_val = row.get(col_name)
                    
                    if col_required:
                        if col_val is None or (isinstance(col_val, str) and not col_val.strip()):
                            errors.append(f"Row {row_idx + 1} column '{col.get('label', col_name)}' is required")
                            
                    if col_val is not None:
                        pattern = col.get("pattern")
                        if pattern and isinstance(col_val, str):
                            if not re.match(pattern, col_val):
                                errors.append(f"Row {row_idx + 1} column '{col.get('label', col_name)}' format is invalid")
                                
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
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, created_at FROM templates")
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r["id"], "name": r["name"], "created_at": r["created_at"]} for r in rows]

@app.get("/api/templates/{template_id}")
def get_template(template_id: int):
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, fields_schema, layout_template, created_at FROM templates WHERE id = ?", (template_id,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        raise HTTPException(status_code=404, detail="Template not found")
        
    return {
        "id": row["id"],
        "name": row["name"],
        "fields_schema": json.loads(row["fields_schema"]),
        "layout_template": json.loads(row["layout_template"]),
        "created_at": row["created_at"]
    }

class CreateTemplateRequest(BaseModel):
    name: str
    fields_schema: dict
    layout_template: dict

@app.post("/api/templates")
def create_template(req: CreateTemplateRequest):
    conn = database.get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO templates (name, fields_schema, layout_template) VALUES (?, ?, ?)",
            (req.name, json.dumps(req.fields_schema), json.dumps(req.layout_template))
        )
        conn.commit()
        new_id = cursor.lastrowid
        conn.close()
        return {"status": "success", "id": new_id, "message": "Template created successfully"}
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Template with name '{req.name}' already exists.")
    except Exception as e:
        conn.close()
        print(traceback.print_exc())
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/templates/{template_id}")
def delete_template(template_id: int):
    conn = database.get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id FROM templates WHERE id = ?", (template_id,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            raise HTTPException(status_code=404, detail="Template not found")
            
        cursor.execute("DELETE FROM templates WHERE id = ?", (template_id,))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Template deleted successfully"}
    except Exception as e:
        conn.close()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/templates/parse")
def post_parse_template(file: UploadFile = File(...), name: str = Form(...)):
    try:
        # Create a temp file to store uploaded PDF
        temp_fd, temp_path = tempfile.mkstemp(suffix=".pdf")
        os.close(temp_fd)
        
        with open(temp_path, "wb") as f:
            f.write(file.file.read())
            
        # Parse PDF to schema and layout using agent
        result = parse_pdf_to_template(temp_path, name)
        
        # Cleanup temp file
        if os.path.exists(temp_path):
            os.remove(temp_path)
            
        return result
    except Exception as e:
        if 'temp_path' in locals() and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=f"Failed to parse template: {str(e)}")

@app.post("/api/templates/{template_id}/generate", response_class=FileResponse)
def post_generate_dynamic_pdf_endpoint(template_id: int, data: dict, background_tasks: BackgroundTasks):
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name, fields_schema, layout_template FROM templates WHERE id = ?", (template_id,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        raise HTTPException(status_code=404, detail="Template not found")
        
    try:
        schema = json.loads(row["fields_schema"])
        layout = json.loads(row["layout_template"])
        
        # Validate input against schema
        validate_dynamic_payload(schema, data)
        
        # Create a temporary file path for ReportLab output
        temp_fd, temp_path = tempfile.mkstemp(suffix=".pdf")
        os.close(temp_fd)
        
        # Generate the PDF
        generate_dynamic_pdf(layout, data, temp_path)
        
        # Schedule the temporary file removal in background
        background_tasks.add_task(remove_temp_file, temp_path)
        
        safe_name = re_safe_filename(row["name"])
        return FileResponse(
            path=temp_path,
            filename=f"{safe_name}_document.pdf",
            media_type="application/pdf"
        )
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as e:
        if 'temp_path' in locals() and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=f"Failed to generate dynamic PDF: {str(e)}")

# Legacy fallback endpoints for direct REST API integrations
@app.post("/api/generate/list-of-directors", response_class=FileResponse)
def legacy_generate_directors(data: dict, background_tasks: BackgroundTasks):
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM templates WHERE name = ?", ("List of Directors",))
    row = cursor.fetchone()
    conn.close()
    if not row:
         # Seed if not already run
         database.init_db()
         conn = database.get_db_connection()
         cursor = conn.cursor()
         cursor.execute("SELECT id FROM templates WHERE name = ?", ("List of Directors",))
         row = cursor.fetchone()
         conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Default List of Directors template not found in database.")
    return post_generate_dynamic_pdf_endpoint(row["id"], data, background_tasks)

@app.post("/api/generate/form-48", response_class=FileResponse)
def legacy_generate_form_48(data: dict, background_tasks: BackgroundTasks):
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM templates WHERE name = ?", ("Form 48 Agent Authorisation",))
    row = cursor.fetchone()
    conn.close()
    if not row:
         database.init_db()
         conn = database.get_db_connection()
         cursor = conn.cursor()
         cursor.execute("SELECT id FROM templates WHERE name = ?", ("Form 48 Agent Authorisation",))
         row = cursor.fetchone()
         conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Default Form 48 template not found in database.")
    return post_generate_dynamic_pdf_endpoint(row["id"], data, background_tasks)
