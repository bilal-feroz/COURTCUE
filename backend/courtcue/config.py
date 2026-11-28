"""Runtime configuration, read once from environment variables.

Every secret (Anthropic, Deepgram) comes from the environment. Nothing here is
ever shipped to the glasses bundle.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader so we don't need python-dotenv. Existing env wins."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_dotenv(BACKEND_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "COURTCUE_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'courtcue.db').as_posix()}"
        )
    )
    # Speech-to-text provider: "whisper_local" | "deepgram" | "none"
    stt_provider: str = field(default_factory=lambda: os.environ.get("COURTCUE_STT_PROVIDER", "whisper_local"))
    whisper_model: str = field(default_factory=lambda: os.environ.get("COURTCUE_WHISPER_MODEL", "base.en"))
    whisper_device: str = field(default_factory=lambda: os.environ.get("COURTCUE_WHISPER_DEVICE", "cpu"))
    whisper_compute_type: str = field(default_factory=lambda: os.environ.get("COURTCUE_WHISPER_COMPUTE", "int8"))
    # Small model for mid-sentence (interim) passes; "none" disables them.
    whisper_interim_model: str = field(default_factory=lambda: os.environ.get("COURTCUE_WHISPER_INTERIM_MODEL", "tiny.en"))
    whisper_threads: int = field(default_factory=lambda: int(os.environ.get("COURTCUE_WHISPER_THREADS", "4")))
    deepgram_api_key: str = field(default_factory=lambda: os.environ.get("DEEPGRAM_API_KEY", ""))
    deepgram_model: str = field(default_factory=lambda: os.environ.get("COURTCUE_DEEPGRAM_MODEL", "nova-3"))

    # Unknown-term explanations through Claude. Off when no key is present.
    anthropic_api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))
    claude_model: str = field(default_factory=lambda: os.environ.get("COURTCUE_CLAUDE_MODEL", "claude-sonnet-5-5"))
    claude_effort: str = field(default_factory=lambda: os.environ.get("COURTCUE_CLAUDE_EFFORT", "low"))
    # "adaptive" (model decides) or "off" (Sonnet 5.5 between_tools: no thinking, lowest latency).
    claude_thinking: str = field(default_factory=lambda: os.environ.get("COURTCUE_CLAUDE_THINKING", "adaptive"))
    ai_timeout_s: float = field(default_factory=lambda: _float("COURTCUE_AI_TIMEOUT_S", 8.0))
    ai_enabled: bool = field(default_factory=lambda: _bool("COURTCUE_AI_ENABLED", True))

    # Terminology behaviour
    term_cooldown_s: float = field(default_factory=lambda: _float("COURTCUE_TERM_COOLDOWN_S", 45.0))
    min_display_confidence: float = field(default_factory=lambda: _float("COURTCUE_MIN_CONFIDENCE", 0.55))

    # Privacy: short context snippets (<= 12 words) are kept only for unknown or
    # saved terms so the interpreter can review them. Raw audio is never stored.
    keep_context_snippets: bool = field(default_factory=lambda: _bool("COURTCUE_KEEP_SNIPPETS", True))

    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip() for o in os.environ.get("COURTCUE_CORS_ORIGINS", "*").split(",") if o.strip()
        )
    )

    @property
    def ai_available(self) -> bool:
        return self.ai_enabled and bool(self.anthropic_api_key)


settings = Settings()
