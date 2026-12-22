import os
import tempfile

# Os testes nunca tocam no banco real.
os.environ["CS_ANALYZER_DATA"] = tempfile.mkdtemp(prefix="cs-analyzer-test-")
os.environ.setdefault(
    "AWPY_DATA_DIR", os.path.join(os.environ["LOCALAPPDATA"], "cs-analyzer", "awpy-data")
)
