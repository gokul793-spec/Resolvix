from pathlib import Path

_agentic_app = Path(__file__).resolve().parents[2] / "agentic-ai" / "app"
if _agentic_app.is_dir():
    __path__.append(str(_agentic_app))