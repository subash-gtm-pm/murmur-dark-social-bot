"""Runtime configuration. Defaults run the full demo offline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def repo_root() -> Path:
    override = os.environ.get("MURMUR_ROOT")
    if override:
        return Path(override)
    here = Path(__file__).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / "pyproject.toml").exists() and (candidate / "src" / "murmur").exists():
            return candidate
    return Path.cwd()


def load_dotenv(path: Path) -> None:
    """Load KEY=VALUE pairs. Existing environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    data_dir: Path
    signing_secret: str = "dev-only-change-me"
    webhook_secret: str = "dev-webhook-secret"
    survey_delay_seconds: int = 0
    reminder_delay_seconds: int = 259_200
    classifier: str = "rules"
    llm_provider: str = "mock"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-5"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.1"
    crm_provider: str = "mock"
    hubspot_token: str = ""
    hubspot_base_url: str = "https://api.hubapi.com"
    salesforce_instance_url: str = ""
    salesforce_token: str = ""
    rate_limit_per_minute: int = 60
    public_base_url: str = "http://127.0.0.1:4317"
    dashboard_url: str = "http://127.0.0.1:4318"
    demo_seed: int = 11
    public_classify: bool = True
    cors_origins: str = "*"

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "murmur.sqlite"

    @property
    def warehouse_path(self) -> Path:
        return self.data_dir / "warehouse.duckdb"

    @property
    def eval_report_path(self) -> Path:
        return self.data_dir / "eval_report.json"

    @property
    def results_path(self) -> Path:
        return self.data_dir / "results.json"


def load_settings() -> Settings:
    root = repo_root()
    load_dotenv(root / ".env")
    data = Path(os.environ.get("MURMUR_DATA_DIR", "data"))
    if not data.is_absolute():
        data = root / data
    data.mkdir(parents=True, exist_ok=True)
    return Settings(
        data_dir=data,
        signing_secret=os.environ.get("MURMUR_SIGNING_SECRET", "dev-only-change-me"),
        webhook_secret=os.environ.get("MURMUR_WEBHOOK_SECRET", "dev-webhook-secret"),
        survey_delay_seconds=_env_int("MURMUR_SURVEY_DELAY_SECONDS", 0),
        reminder_delay_seconds=_env_int("MURMUR_REMINDER_DELAY_SECONDS", 259_200),
        classifier=os.environ.get("MURMUR_CLASSIFIER", "rules"),
        llm_provider=os.environ.get("MURMUR_LLM_PROVIDER", "mock"),
        openai_api_key=os.environ.get("MURMUR_OPENAI_API_KEY", ""),
        openai_model=os.environ.get("MURMUR_OPENAI_MODEL", "gpt-4o-mini"),
        anthropic_api_key=os.environ.get("MURMUR_ANTHROPIC_API_KEY", ""),
        anthropic_model=os.environ.get("MURMUR_ANTHROPIC_MODEL", "claude-sonnet-4-5"),
        ollama_base_url=os.environ.get("MURMUR_OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        ollama_model=os.environ.get("MURMUR_OLLAMA_MODEL", "llama3.1"),
        crm_provider=os.environ.get("MURMUR_CRM_PROVIDER", "mock"),
        hubspot_token=os.environ.get("MURMUR_HUBSPOT_TOKEN", ""),
        hubspot_base_url=os.environ.get("MURMUR_HUBSPOT_BASE_URL", "https://api.hubapi.com"),
        salesforce_instance_url=os.environ.get("MURMUR_SALESFORCE_INSTANCE_URL", ""),
        salesforce_token=os.environ.get("MURMUR_SALESFORCE_TOKEN", ""),
        rate_limit_per_minute=_env_int("MURMUR_RATE_LIMIT_PER_MINUTE", 60),
        public_base_url=os.environ.get("MURMUR_PUBLIC_BASE_URL", "http://127.0.0.1:4317"),
        dashboard_url=os.environ.get("MURMUR_DASHBOARD_URL", "http://127.0.0.1:4318"),
        demo_seed=_env_int("MURMUR_DEMO_SEED", 11),
        public_classify=_env_bool("MURMUR_PUBLIC_CLASSIFY", True),
        cors_origins=os.environ.get("MURMUR_CORS_ORIGINS", "*"),
    )
