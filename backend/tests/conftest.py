import os
import sys
from pathlib import Path

# Tests never touch the real session database or call paid APIs.
os.environ.setdefault("COURTCUE_DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("COURTCUE_STT_PROVIDER", "none")
os.environ["ANTHROPIC_API_KEY"] = ""

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
