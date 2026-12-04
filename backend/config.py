"""Local-first configuration. Credentials stay on the backend."""

import os
from contextvars import ContextVar
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DEVPILOT_DATA", str(ROOT / ".devpilot"))).resolve()
DATA.mkdir(parents=True, exist_ok=True)
SNAPSHOTS = DATA / "snapshots"
SNAPSHOTS.mkdir(exist_ok=True)
MAX_FILES = int(os.environ.get("DEVPILOT_MAX_INDEX_FILES", "4000"))
MAX_FILE_BYTES = int(os.environ.get("DEVPILOT_MAX_INDEX_FILE_BYTES", "1000000"))
MAX_TOTAL_BYTES = int(os.environ.get("DEVPILOT_MAX_INDEX_BYTES", "40000000"))
MAX_COVERAGE_ENTRIES = 20_000
IGNORE = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".devpilot",
    "dist",
    "build",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".next",
    "vendor",
}
SUFFIXES = {
    ".py",
    ".pyi",
    ".java",
    ".md",
    ".rst",
    ".txt",
    ".toml",
    ".cfg",
    ".ini",
    ".yaml",
    ".yml",
    ".json",
    ".xml",
    ".gradle",
    ".kts",
    ".kt",
    ".groovy",
    ".properties",
    ".sql",
    ".html",
    ".css",
    ".scss",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".c",
    ".h",
    ".cpp",
    ".cc",
    ".cxx",
    ".hpp",
    ".hh",
    ".hxx",
    ".go",
    ".rs",
    ".cs",
    ".csproj",
    ".sln",
    ".mod",
    ".sum",
    ".cmake",
}

TEXT_FILENAMES = {"Dockerfile", "Makefile", "MANIFEST.in", "gradlew", "mvnw"}


LOCAL_COMPARISON_MODELS = {
    "qwen2.5-coder:14b": "http://127.0.0.1:11434",
    "qwen3-saluki": "http://127.0.0.1:11435",
}
COMPARISON_MODEL = ContextVar("comparison_model", default=None)


def provider_settings():
    config = {
        "base_url": os.environ.get("DEVPILOT_LLM_BASE_URL", "").rstrip("/"),
        "model": os.environ.get("DEVPILOT_LLM_MODEL", ""),
        "proposal_model": os.environ.get("DEVPILOT_PROPOSAL_MODEL", ""),
        "api_key": os.environ.get("DEVPILOT_API_KEY", ""),
        "embedding_model": os.environ.get("DEVPILOT_EMBEDDING_MODEL", ""),
        "embedding_base_url": os.environ.get("DEVPILOT_EMBEDDING_BASE_URL", "").rstrip("/"),
        "embedding_revision": os.environ.get("DEVPILOT_EMBEDDING_REVISION", ""),
    }
    model = COMPARISON_MODEL.get()
    if model:
        embedding_url = config["embedding_base_url"] or config["base_url"]
        if embedding_url not in {"http://127.0.0.1:11434/v1", "http://localhost:11434/v1"}:
            config["embedding_model"] = ""
        config.update(
            model=model,
            base_url=LOCAL_COMPARISON_MODELS[model] + "/v1",
            api_key="",
            embedding_base_url=embedding_url,
        )
    return config


def agent_enabled():
    return os.environ.get("DEVPILOT_LANGGRAPH_ENABLED", "").lower() in ("1", "true", "yes")


def legacy_execution_enabled():
    return os.environ.get("DEVPILOT_LEGACY_EXECUTION", "0").lower() in ("1", "true", "yes")
