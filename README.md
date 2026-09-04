# Dynamic PDF Document Generator & AI Agent Parser

A fully database-driven web application designed to parse documents visually using a multimodal AI agent, register dynamic schemas in SQLite3, render forms on the fly, and compile customized PDF outputs via ReportLab layout engines.

---

## 1. System Architecture

```mermaid
graph TD
    User([Browser User]) <-->|Port 5000| Flask[Flask Frontend]
    Flask <-->|Proxy API | FastAPI[FastAPI Backend]
    FastAPI <-->|Store / Retrieve| DB[(SQLite3 Database)]
    FastAPI -->|Multimodal Visual Scan| Gemini[Gemini 2.5 Flash]
    FastAPI -->|Dynamic Story Build| ReportLab[ReportLab PDF Engine]
```

* **Backend (FastAPI)**: Runs on port `8000`. Connects to SQLite3 (`database.db`), validates form payloads dynamically against runtime JSON schemas, and compiles PDF layouts from structured layout files. Calls the `google-genai` SDK to parse visual page layouts, using the model named by `GEMINI_MODEL` (default `gemini-2.5-flash`).
* **Frontend (Flask)**: Runs on port `5000`. Serves the dynamic builder interface. Reads the list of templates from the database, renders matching HTML input forms automatically, and manages template uploads and interactive confirmation grids.
* **Dependencies**: Pinned in `requirements.txt` (runtime) and `requirements-dev.txt` (adds the test suite). A virtual environment is recommended but not required.

---

## 2. API Reference Routes

### A. Backend Service (FastAPI - Port `8000`)

| Method | Endpoint | Payload / Parameters | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/` | *None* | Health status and active endpoints list |
| **GET** | `/api/templates` | *None* | Lists all templates in the database |
| **GET** | `/api/templates/{id}` | *None* | Retrieves fields schema and elements layout |
| **POST** | `/api/templates` | JSON template config | Stores a new template specification |
| **DELETE** | `/api/templates/{id}` | *None* | Deletes a template from the database |
| **POST** | `/api/templates/parse` | `Multipart/Form-Data` (`file`, `name`) | Multimodal PDF visual analysis & schema generation |
| **POST** | `/api/templates/{id}/generate` | JSON dynamic values | Validates values and compiles dynamic ReportLab PDF |
| **POST** | `/api/generate/list-of-directors` | JSON list of directors | *Legacy compatibility endpoint* |
| **POST** | `/api/generate/form-48` | JSON Form 48 values | *Legacy compatibility endpoint* |

### B. Frontend Service (Flask Proxy - Port `5000`)

| Method | Route | Output | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/` | HTML | Interactive document builder UI (dynamic form + parser) |
| **GET** | `/templates` | JSON | Lists templates (proxies to FastAPI) |
| **GET** | `/templates/{id}` | JSON | Template detail lookup (proxies to FastAPI) |
| **POST** | `/templates` | JSON status | Stores new template configuration (proxies to FastAPI) |
| **DELETE** | `/templates/{id}` | JSON status | Deletes template from database (proxies to FastAPI) |
| **POST** | `/templates/parse` | JSON schema | PDF file upload parser proxy |
| **POST** | `/templates/{id}/generate` | PDF File | Document download compiler proxy |

---

## 3. How to Run

### Install Dependencies
```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Setup Environment
Copy `.env.example` to `.env` in the root folder and configure your **Gemini API Key** to enable AI parsing:
```env
GEMINI_API_KEY=your_key_here

# Multimodal parser configuration
GEMINI_MODEL=gemini-2.5-flash
GEMINI_TIMEOUT_MS=120000

# Port/URL configurations
FASTAPI_BASE_URL=http://127.0.0.1:8000
FLASK_PORT=5000
FASTAPI_PORT=8000

# Logging (DEBUG | INFO | WARNING | ERROR)
LOG_LEVEL=INFO
```

The database (`backend/database.db`) is created and seeded with the two default templates on first backend startup, so there is no separate migration step.

### Launch Services
Both services run independently; start each in its own terminal.

```powershell
# Terminal 1 - FastAPI backend on port 8000
.\venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --port 8000

# Terminal 2 - Flask frontend on port 5000
.\venv\Scripts\python.exe frontend/app.py
```

Then open <http://127.0.0.1:5000> in a browser.

---

## 4. Testing & Verification

The automated suite lives in `tests/` and runs entirely offline — it uses a throwaway SQLite database and never calls the Gemini API, so no API key or network access is required.

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\venv\Scripts\python.exe -m pytest
```

| File | Coverage |
| :--- | :--- |
| `tests/test_api.py` | Template CRUD (including 404 vs. 500 behaviour), payload validation, PDF generation, legacy endpoints |
| `tests/test_pdf_generator.py` | Value escaping vs. layout markup, placeholder handling, date filters, Jinja sandboxing, end-to-end PDF build |
| `tests/test_agent_parser.py` | Model/timeout configuration, JSON extraction from model responses, response contract validation |
