"""Where things live. Tests always override both directories."""
import os
from pathlib import Path


def config_dir():
    return Path(os.environ.get("BW_CONFIG_DIR") or Path.home() / ".config" / "business-workspace")


def state_dir():
    return Path(os.environ.get("BW_STATE_DIR") or Path.home() / ".local" / "state" / "business-workspace")


def tool_root():
    """The main repo that holds this machinery (machinery/lib/bwlib/paths.py -> repo root)."""
    return Path(__file__).resolve().parents[3]
