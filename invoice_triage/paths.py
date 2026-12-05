"""Configuration location, relative to the repository root."""
from pathlib import Path

CONFIG_DIR = Path("config")
CONFIG = CONFIG_DIR / "config.json"
MODEL_CONFIG = CONFIG_DIR / "model.example.json"
