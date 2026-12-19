"""Centralized path and runtime configuration."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
PROFILE_DIR = BASE_DIR / "chrome_profile"

MOVIES_CSV_PATH = DATA_DIR / "movies.csv"
SEND_LOG_PATH = DATA_DIR / "send_log.csv"
CLUSTER_PLOT_PATH = OUTPUT_DIR / "cluster_analysis.png"
CHROMEDRIVER_PATH = BASE_DIR / "chromedriver.exe"

RUBIKA_URL = "https://m.rubika.ir"
DEFAULT_CHANNEL_URL = "https://m.rubika.ir/Movie69"
MASTERPIECE_MIN_SCORE = 7.0
