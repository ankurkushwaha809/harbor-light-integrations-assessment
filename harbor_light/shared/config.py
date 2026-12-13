import json
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "harbor_light.json"


def load_config():
    return json.loads(CONFIG_PATH.read_text())
