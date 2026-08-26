import os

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

import requests
from flask import Flask, render_template, request, jsonify, Response

app = Flask(__name__)

# FastAPI base URL configured via environment or defaulting to local
FASTAPI_BASE_URL = os.getenv("FASTAPI_BASE_URL", "http://127.0.0.1:8000")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/templates", methods=["GET"])
def get_templates():
    try:
        r = requests.get(f"{FASTAPI_BASE_URL}/api/templates", timeout=30)
        return Response(r.content, status=r.status_code, content_type="application/json")
    except requests.RequestException as e:
        return jsonify({"error": "Failed to connect to backend", "details": str(e)}), 502


@app.route("/templates/<int:template_id>", methods=["GET"])
def get_template(template_id):
    try:
        r = requests.get(f"{FASTAPI_BASE_URL}/api/templates/{template_id}", timeout=30)
        return Response(r.content, status=r.status_code, content_type="application/json")
    except requests.RequestException as e:
        return jsonify({"error": "Failed to connect to backend", "details": str(e)}), 502


@app.route("/templates/<int:template_id>", methods=["DELETE"])
def delete_template(template_id):
    try:
        r = requests.delete(f"{FASTAPI_BASE_URL}/api/templates/{template_id}", timeout=30)
        return Response(r.content, status=r.status_code, content_type="application/json")
    except requests.RequestException as e:
        return jsonify({"error": "Failed to connect to backend", "details": str(e)}), 502


@app.route("/templates/parse", methods=["POST"])
def parse_template():
    if 'file' not in request.files or 'name' not in request.form:
        return jsonify({"error": "Missing file or template name"}), 400
        
    uploaded_file = request.files['file']
    name = request.form['name']
    
    if uploaded_file.filename == '':
        return jsonify({"error": "No file selected"}), 400
        
    try:
        files = {"file": (uploaded_file.filename, uploaded_file.read(), uploaded_file.mimetype)}
        data = {"name": name}
        r = requests.post(f"{FASTAPI_BASE_URL}/api/templates/parse", files=files, data=data, timeout=120)
        return Response(r.content, status=r.status_code, content_type="application/json")
    except requests.RequestException as e:
        return jsonify({"error": "Failed to parse template via backend", "details": str(e)}), 502


@app.route("/templates", methods=["POST"])
def save_template():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400
        
    try:
        r = requests.post(f"{FASTAPI_BASE_URL}/api/templates", json=data, timeout=30)
        return Response(r.content, status=r.status_code, content_type="application/json")
    except requests.RequestException as e:
        return jsonify({"error": "Failed to save template via backend", "details": str(e)}), 502


@app.route("/templates/<int:template_id>/generate", methods=["POST"])
def generate_pdf(template_id):
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400
        
    try:
        r = requests.post(f"{FASTAPI_BASE_URL}/api/templates/{template_id}/generate", json=data, timeout=120)
        if not r.ok:
            return Response(r.content, status=r.status_code, content_type="application/json")
            
        return Response(
            r.content,
            status=200,
            content_type="application/pdf",
            headers={
                "Content-Disposition": r.headers.get("Content-Disposition", 'attachment; filename="document.pdf"')
            }
        )
    except requests.RequestException as e:
        return jsonify({"error": "Failed to generate PDF via backend", "details": str(e)}), 502


# ----------------------------------------------------
# Legacy backward compatibility proxies
# ----------------------------------------------------
@app.route("/generate/list-of-directors", methods=["POST"])
def generate_list_of_directors():
    data = request.get_json(silent=True)
    try:
        r = requests.post(f"{FASTAPI_BASE_URL}/api/generate/list-of-directors", json=data, timeout=120)
        if not r.ok:
            return Response(r.content, status=r.status_code, content_type="application/json")
        return Response(
            r.content,
            status=200,
            content_type="application/pdf",
            headers={"Content-Disposition": r.headers.get("Content-Disposition", 'attachment; filename="List_of_Directors.pdf"')}
        )
    except requests.RequestException as e:
        return jsonify({"error": "Failed to connect to FastAPI", "details": str(e)}), 502


@app.route("/generate/form-48", methods=["POST"])
def generate_form_48():
    data = request.get_json(silent=True)
    try:
        r = requests.post(f"{FASTAPI_BASE_URL}/api/generate/form-48", json=data, timeout=120)
        if not r.ok:
            return Response(r.content, status=r.status_code, content_type="application/json")
        return Response(
            r.content,
            status=200,
            content_type="application/pdf",
            headers={"Content-Disposition": r.headers.get("Content-Disposition", 'attachment; filename="form_48.pdf"')}
        )
    except requests.RequestException as e:
        return jsonify({"error": "Failed to connect to FastAPI", "details": str(e)}), 502


if __name__ == "__main__":
    flask_port = int(os.getenv("FLASK_PORT", 5000))
    app.run(
        host="127.0.0.1",
        port=flask_port,
        debug=True
    )