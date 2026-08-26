"""Stage 8 configuration."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent
BASELINE_DIR = ROOT / "baseline"
REPORTS_DIR = ROOT / "reports"
CASES_FILE = ROOT / "eval_cases_v1.json"

JUDGE_MODEL = os.getenv("JUDGE_MODEL", "openrouter/free")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
JUDGE_MAX_REQUESTS = int(os.getenv("STAGE8_JUDGE_MAX_REQUESTS", "20"))
REGRESSION_TOLERANCE = float(os.getenv("STAGE8_REGRESSION_TOLERANCE", "0.0"))
