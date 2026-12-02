from flask import Blueprint, redirect

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():
    """Redirect the root URL to the web chat interface."""
    return redirect("/chat")


@main_bp.get("/health")
def health():
    """Return a lightweight health-check payload."""
    return {"status": "ok"}
