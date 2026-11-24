import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ANALYZER_DIR = ROOT_DIR / "LLM-Based-Software-Requirement-Quality-Analyser"
if str(ANALYZER_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZER_DIR))
