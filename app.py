import os
import json
import requests

from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ["SECRET_KEY"],
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
    MAX_CONTENT_LENGTH=64 * 1024,
)
CSRFProtect(app)

ADMIN_USERNAME = os.environ["ADMIN_USERNAME"]
ADMIN_PASSWORD_HASH = os.environ["ADMIN_PASSWORD_HASH"]
PTERO_URL = os.getenv("PTERODACTYL_URL", "").rstrip("/")
PTERO_KEY = os.getenv("PTERODACTYL_API_KEY", "")


def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login"))
        return func(*args, **kwargs)
    return wrapper


def api_request(method, endpoint, payload=None):
    if not PTERO_URL or not PTERO_KEY:
        raise RuntimeError("Pterodactyl API is not configured.")
    response = requests.request(
        method,
        f"{PTERO_URL}/api/application/{endpoint}",
        headers={
            "Authorization": f"Bearer {PTERO_KEY}",
            "Accept": "Application/vnd.pterodactyl.v1+json",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=20,
    )
    if not response.ok:
        raise RuntimeError(
            f"Pterodactyl returned HTTP {response.status_code}: {response.text[:400]}"
        )
    return response.json() if response.content else {}


@app.route("/", methods=["GET", "POST"])
def login():
    if session.get("admin"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if username == ADMIN_USERNAME and check_password_hash(ADMIN_PASSWORD_HASH, password):
            session.clear()
            session["admin"] = True
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "error")
    return render_template("login.html")


@app.route("/dashboard")
@admin_required
def dashboard():
    servers, api_error = [], None
    try:
        result = api_request("GET", "servers?per_page=100")
        servers = result.get("data", [])
    except Exception as exc:
        api_error = str(exc)
    return render_template(
        "dashboard.html",
        servers=servers,
        api_error=api_error,
        api_configured=bool(PTERO_URL and PTERO_KEY),
    )


@app.route("/create-server", methods=["POST"])
@admin_required
def create_server():
    try:
        name = request.form.get("name", "").strip()
        user_id = int(request.form.get("user_id", ""))
        egg_id = int(request.form.get("egg_id", ""))
        allocation_id = int(request.form.get("allocation_id", ""))
        memory = int(request.form.get("memory", ""))
        disk = int(request.form.get("disk", ""))
        cpu = int(request.form.get("cpu", ""))
        docker_image = request.form.get("docker_image", "").strip()
        startup = request.form.get("startup", "").strip()
        environment = json.loads(request.form.get("environment", "{}"))

        if not name or len(name) > 100:
            raise ValueError("Enter a valid server name.")
        if min(user_id, egg_id, allocation_id, memory, disk, cpu) <= 0:
            raise ValueError("IDs and resource limits must be positive.")
        if not isinstance(environment, dict):
            raise ValueError("Environment must be a JSON object.")
        if not docker_image or not startup:
            raise ValueError("Docker image and startup command are required.")

        payload = {
            "name": name,
            "user": user_id,
            "egg": egg_id,
            "docker_image": docker_image,
            "startup": startup,
            "environment": environment,
            "limits": {"memory": memory, "swap": 0, "disk": disk, "io": 500, "cpu": cpu},
            "feature_limits": {"databases": 1, "allocations": 1, "backups": 1},
            "allocation": {"default": allocation_id},
        }
        result = api_request("POST", "servers", payload)
        server_id = result.get("attributes", {}).get("id", "unknown")
        flash(f"Server created successfully. ID: {server_id}", "success")
    except (ValueError, json.JSONDecodeError) as exc:
        flash(f"Invalid server information: {exc}", "error")
    except Exception as exc:
        flash(f"Server creation failed: {exc}", "error")
    return redirect(url_for("dashboard"))


@app.route("/logout", methods=["POST"])
@admin_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(413)
def too_large(_error):
    return "Request too large", 413


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=3030)
