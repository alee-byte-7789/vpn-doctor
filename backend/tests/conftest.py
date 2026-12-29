"""Point the app at a throwaway database before any app module is imported."""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="vpndoctor-test-")
os.environ.setdefault("VPNDOCTOR_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["VPNDOCTOR_CHECK_INTERVAL"] = "0"
os.environ["VPNDOCTOR_SEED_DEMO"] = "0"
os.environ["VPNDOCTOR_LOG_DIR"] = _tmp
os.environ["VPNDOCTOR_AUTO_DISCOVER"] = "0"
os.environ["VPNDOCTOR_TRAFFIC_INTERVAL"] = "0"
os.environ["VPNDOCTOR_ENABLE_SIMULATION"] = "1"  # unit tests still exercise the simulator code path

from pathlib import Path  # noqa: E402

for f in (Path(__file__).parent / "fixtures").glob("*"):
    try:
        f.chmod(0o600)
    except OSError:
        pass
