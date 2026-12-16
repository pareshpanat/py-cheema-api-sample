import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# Keep the tests' SQLite files (orders, scheduler lock, audit log) out of the project folder.
# APP_* variables override config/app.toml: APP_DATABASE__PATH sets database.path.
TEST_DATA_DIR = Path(tempfile.mkdtemp(prefix="cheema-sample-tests-"))
os.environ.setdefault("APP_DATABASE__PATH", str(TEST_DATA_DIR / "sample.db"))
# A short carrier timeout so the timeout test doesn't wait two seconds.
os.environ.setdefault("APP_SHIPPING__TIMEOUT", "200ms")
