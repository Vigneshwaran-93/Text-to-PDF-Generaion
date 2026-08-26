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

* **Backend (FastAPI)**: Runs on port `8000`. Connects to SQLite3 (`database.db`), validates form payloads dynamically against runtime JSON schemas, and compiles PDF layouts from structured layout files. Calls the `google-genai` SDK using `gemini-2.5-flash` to parse visual page layouts.
* **Frontend (Flask)**: Runs on port `5000`. Serves the dynamic builder interface. Reads the list of templates from the database, renders matching HTML input forms automatically, and manages template uploads and interactive confirmation grids.
* **Venv & launcher**: Uses Python virtual environment (`venv/`) and launcher batch script (`start.cmd`).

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

### Setup Environment
Make sure to create a `.env` file in the root folder (pre-filled with configurations) and configure your **Gemini API Key** to enable AI parsing:
```env
GEMINI_API_KEY=your_key_here
FASTAPI_BASE_URL=http://127.0.0.1:8000
FLASK_PORT=5000
FASTAPI_PORT=8000
```

### Launch Services
You can boot both the FastAPI backend and Flask frontend servers concurrently and automatically open the application in your default browser using the launcher script:
```powershell
.\start.cmd
```

---

## 4. Testing & Verification

Automated test endpoints are implemented in the `Testing/` folder:

* **Basic Verification Suite** (legacy endpoints check + database API checks):
  ```powershell
  .\venv\Scripts\python.exe Testing/test_endpoints.py
  ```
* **Multimodal Visual Parser Test** (submits a local sample PDF to the Gemini multimodal API and writes the extracted schema to `parsed_template_result.json`):
  ```powershell
  .\venv\Scripts\python.exe Testing/test_multimodal_parser.py
  ```
