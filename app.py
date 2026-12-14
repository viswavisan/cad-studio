"""
FastAPI ASGI Server for CAD Studio
Unified host serving:
  - /           -> Common CAD Studio home page (choose HomeCAD or ProtoBoard CAD)
  - /homecad/   -> HomeCAD Architectural Floorplan & 3D Building Studio
  - /protocad/  -> ProtoBoard CAD Electronics & Perfboard Prototyping Studio

Run with:
    python app.py
or:
    uvicorn app:app --reload --port 5000
"""

import configparser
import json
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse

BASE_DIR = Path(__file__).resolve().parent
INDEX_HTML = BASE_DIR / "index.html"
PROPERTIES_FILE = BASE_DIR / "properties.ini"
DEFAULT_PORT = 5000
DEFAULT_SNAPSHOT_COUNT = 20


def _read_ini_config() -> configparser.ConfigParser:
    """Reads properties.ini if present."""
    cfg = configparser.ConfigParser()
    if PROPERTIES_FILE.exists():
        try:
            cfg.read(PROPERTIES_FILE, encoding="utf-8")
        except Exception:
            pass
    return cfg


def _resolve_studio_dir(studio_id: str, option: str, default_subdir: str) -> Path:
    """Resolves a studio's models or custom_components directory from properties.ini."""
    cfg = _read_ini_config()
    raw = cfg.get(studio_id, option, fallback="").strip()
    if raw:
        candidate = Path(raw).expanduser()
        target = candidate if (candidate.is_absolute() or raw.startswith(("/", "\\"))) else (BASE_DIR / candidate)
    else:
        target = BASE_DIR / studio_id / default_subdir
    target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_models_dir(studio_id: str) -> Path:
    """Returns active models directory for the specified studio."""
    return _resolve_studio_dir(studio_id, "models_dir", "models")


def get_custom_dir(studio_id: str) -> Path:
    """Returns active custom_components directory for the specified studio."""
    return _resolve_studio_dir(studio_id, "custom_dir", "custom_components")


def get_server_port() -> int:
    """Returns configured HTTP port from properties.ini."""
    cfg = _read_ini_config()
    try:
        return max(1, min(65535, cfg.getint("cad", "port", fallback=DEFAULT_PORT)))
    except Exception:
        return DEFAULT_PORT


def get_git_version_info() -> Dict[str, str]:
    """Builds a version string from the latest git commit datetime."""
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--format=%h|%cd", "--date=format:%Y.%m.%d-%H:%M"],
            cwd=BASE_DIR,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
        if out and "|" in out:
            short_hash, commit_dt = out.split("|", 1)
            return {"version": f"v{commit_dt}", "commit": short_hash}
    except Exception:
        pass
    return {"version": "dev", "commit": ""}


def load_studio_config(studio_id: str, spec: Dict[str, Any]) -> Dict[str, Any]:
    """Reads runtime settings for a specific CAD studio."""
    cfg = _read_ini_config()
    fallback_count = spec["default_snapshot_count"]
    try:
        raw_count = cfg.getint(
            studio_id,
            "snapshot_count",
            fallback=cfg.getint("cad", "snapshot_count", fallback=fallback_count),
        )
        snapshot_count = max(1, raw_count)
    except Exception:
        snapshot_count = fallback_count

    ver_info = get_git_version_info()
    return {
        "studio": studio_id,
        "title": spec["title"],
        "snapshot_count": snapshot_count,
        "version": ver_info["version"],
        "commit": ver_info["commit"],
        "models_dir": str(get_models_dir(studio_id)),
        "custom_dir": str(get_custom_dir(studio_id)),
        "default_model": spec["default_model"],
    }


def resolve_json_path(base_dir: Path, filename: str) -> Path:
    """Normalizes and restricts JSON filenames inside a target workspace folder."""
    clean_name = Path(filename.strip()).name
    if not clean_name or clean_name in (".", ".."):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not clean_name.lower().endswith(".json"):
        clean_name += ".json"
    return base_dir / clean_name


def _homecad_custom_summary(f: Path, data: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "filename": f.name,
        "name": data.get("name", f.stem),
        "width": data.get("width", 4),
        "height": data.get("height", 4),
        "wallCount": len(data.get("walls", [])),
        "roomCount": len(data.get("rooms", [])),
        "itemCount": len(data.get("items", [])),
    }


def _protocad_custom_summary(f: Path, data: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "filename": f.name,
        "name": data.get("name", f.stem),
        "cols": data.get("cols", 1),
        "rows": data.get("rows", 1),
        "compCount": len(data.get("components", [])),
        "wireCount": len(data.get("wires", [])),
    }


STUDIOS: Dict[str, Dict[str, Any]] = {
    "homecad": {
        "title": "HomeCAD",
        "html_file": BASE_DIR / "homecad" / "homecad.html",
        "default_model": "floorplan_default.json",
        "default_snapshot_count": 20,
        "project_alias": "/api/project",
        "custom_summary": _homecad_custom_summary,
    },
    "protocad": {
        "title": "ProtoBoard CAD",
        "html_file": BASE_DIR / "protocad" / "protocad.html",
        "default_model": "circuit_default.json",
        "default_snapshot_count": 10,
        "project_alias": "/api/circuit",
        "custom_summary": _protocad_custom_summary,
    },
}


def list_studio_models(studio_id: str, default_model: str) -> List[str]:
    """Lists sorted JSON model filenames for a studio, placing default first."""
    models_dir = get_models_dir(studio_id)
    return sorted(
        (f.name for f in models_dir.glob("*.json")),
        key=lambda name: (name != default_model, name.lower()),
    )


def list_studio_custom_components(
    studio_id: str,
    summary_fn: Callable[[Path, Dict[str, Any]], Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Lists saved reusable custom component/block summaries for a studio."""
    custom_dir = get_custom_dir(studio_id)
    items: List[Dict[str, Any]] = []
    for f in sorted(custom_dir.glob("*.json"), key=lambda p: p.name.lower()):
        try:
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            items.append(summary_fn(f, data))
        except Exception:
            continue
    return items


def create_studio_router(studio_id: str, spec: Dict[str, Any]) -> APIRouter:
    """Creates a namespaced FastAPI router for a CAD studio."""
    router = APIRouter()
    html_file: Path = spec["html_file"]
    default_model: str = spec["default_model"]
    custom_summary_fn = spec["custom_summary"]

    @router.get(f"/{studio_id}")
    async def redirect_to_trailing_slash():
        """Ensures relative API/asset URLs resolve under /{studio_id}/."""
        return RedirectResponse(url=f"/{studio_id}/", status_code=307)

    @router.get(f"/{studio_id}/")
    async def serve_studio_html():
        if not html_file.exists():
            raise HTTPException(status_code=404, detail=f"{html_file.name} not found")
        return FileResponse(html_file, media_type="text/html")

    @router.get(f"/{studio_id}/api/config")
    async def get_studio_config() -> Dict[str, Any]:
        return load_studio_config(studio_id, spec)

    @router.get(f"/{studio_id}/api/models")
    async def get_models() -> List[str]:
        return list_studio_models(studio_id, default_model)

    @router.get(f"/{studio_id}/api/models/{{filename}}")
    @router.get(f"/{studio_id}/models/{{filename}}")
    async def get_model(filename: str):
        file_path = resolve_json_path(get_models_dir(studio_id), filename)
        if not file_path.exists():
            raise HTTPException(status_code=404, detail=f"Model '{file_path.name}' not found in {file_path.parent}")
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)

    @router.post(f"/{studio_id}/api/models/{{filename}}")
    @router.post(f"/{studio_id}/models/{{filename}}")
    async def save_model(filename: str, data: Dict[str, Any]):
        file_path = resolve_json_path(get_models_dir(studio_id), filename)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return {"status": "success", "filename": file_path.name, "file": str(file_path)}

    @router.delete(f"/{studio_id}/api/models/{{filename}}")
    async def delete_model(filename: str):
        file_path = resolve_json_path(get_models_dir(studio_id), filename)
        if not file_path.exists():
            raise HTTPException(status_code=404, detail=f"Model '{file_path.name}' not found in {file_path.parent}")
        file_path.unlink()
        return {"status": "success", "deleted": file_path.name}

    @router.get(f"/{studio_id}/api/custom_components")
    async def get_custom_components() -> List[Dict[str, Any]]:
        return list_studio_custom_components(studio_id, custom_summary_fn)

    @router.get(f"/{studio_id}/api/custom_components/{{filename}}")
    async def get_custom_component(filename: str):
        file_path = resolve_json_path(get_custom_dir(studio_id), filename)
        if not file_path.exists():
            raise HTTPException(status_code=404, detail=f"Custom component '{file_path.name}' not found")
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)

    @router.post(f"/{studio_id}/api/custom_components/{{filename}}")
    async def save_custom_component(filename: str, data: Dict[str, Any]):
        file_path = resolve_json_path(get_custom_dir(studio_id), filename)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return {"status": "success", "filename": file_path.name, "file": str(file_path)}

    @router.delete(f"/{studio_id}/api/custom_components/{{filename}}")
    async def delete_custom_component(filename: str):
        file_path = resolve_json_path(get_custom_dir(studio_id), filename)
        if not file_path.exists():
            raise HTTPException(status_code=404, detail=f"Custom component '{file_path.name}' not found")
        file_path.unlink()
        return {"status": "success", "deleted": file_path.name}

    alias_path = spec["project_alias"]

    @router.get(f"/{studio_id}{alias_path}")
    async def get_default_project():
        target = get_models_dir(studio_id) / default_model
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"{target} not found")
        with open(target, "r", encoding="utf-8") as f:
            return json.load(f)

    @router.post(f"/{studio_id}{alias_path}")
    async def save_default_project(data: Dict[str, Any]):
        target = get_models_dir(studio_id) / default_model
        with open(target, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return {"status": "success", "file": str(target)}

    return router


app = FastAPI(title="CAD Studio • Unified HomeCAD & ProtoBoard CAD")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def serve_studio_home():
    """Serves the common CAD Studio home page."""
    if not INDEX_HTML.exists():
        raise HTTPException(status_code=404, detail="index.html not found")
    return FileResponse(INDEX_HTML, media_type="text/html")


@app.get("/api/studio")
async def get_studio_overview() -> Dict[str, Any]:
    """Returns studio summary, models, and custom components for the home hub."""
    ver_info = get_git_version_info()
    studios_info: Dict[str, Any] = {}
    for studio_id, spec in STUDIOS.items():
        studios_info[studio_id] = {
            "title": spec["title"],
            "url": f"/{studio_id}/",
            "default_model": spec["default_model"],
            "models": list_studio_models(studio_id, spec["default_model"]),
            "custom_components": list_studio_custom_components(studio_id, spec["custom_summary"]),
            "models_dir": str(get_models_dir(studio_id)),
            "custom_dir": str(get_custom_dir(studio_id)),
        }
    return {
        "version": ver_info["version"],
        "commit": ver_info["commit"],
        "port": get_server_port(),
        "studios": studios_info,
    }


for _studio_id, _studio_spec in STUDIOS.items():
    get_models_dir(_studio_id)
    get_custom_dir(_studio_id)
    app.include_router(create_studio_router(_studio_id, _studio_spec))


if __name__ == "__main__":
    import uvicorn

    port = get_server_port()
    print("\n" + "=" * 64)
    print(f"🎨 CAD Studio Home:         http://127.0.0.1:{port}/")
    print(f"🏠 HomeCAD Studio:          http://127.0.0.1:{port}/homecad/")
    print(f"⚡ ProtoBoard CAD Studio:   http://127.0.0.1:{port}/protocad/")
    print("=" * 64 + "\n")
    uvicorn.run("app:app", host="127.0.0.1", port=port, reload=True)
