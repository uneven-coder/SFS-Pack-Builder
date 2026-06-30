"""Config discovery and loading — SDK style: walk up from cwd to find pack.config.json."""
import json
import os
from pathlib import Path

CONFIG_FILENAME = "pack.config.json"

DEFAULT_CONFIG = {
    "project_name": "MyPack",
    "assets_folder": "assets",
    "output_folder": "build",
    "asset_bundle_label": "my_pack",
    "unity_project_path": "${SFS_UNITY_PROJECT}",
    "unity_path": "${SFS_UNITY_PATH}",
    "platforms": ["windows", "mac", "android", "ios"],
    "pack": {
        "display_name": "My Pack",
        "author": "YourName",
        "version": "1.0.0",
        "description": "An example pack built with SFS Pack Builder.",
        "show_icon": True,
        "icon": "icon.png",
    },
}


def expand_env(value):
    if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
        env_name = value[2:-1]
        return os.environ.get(env_name, "")
    return value


def find_config(start=None):
    """Walk up from start (or cwd) looking for pack.config.json, like git finds .git."""
    cur = Path(start or os.getcwd()).resolve()
    for candidate in [cur, *cur.parents]:
        cfg_path = candidate / CONFIG_FILENAME
        if cfg_path.is_file():
            return cfg_path
    return None


def load_config(start=None):
    cfg_path = find_config(start)
    if cfg_path is None:
        raise FileNotFoundError(
            f"No {CONFIG_FILENAME} found in {start or os.getcwd()} or any parent directory. "
            "Run `sfspack init <project_name>` first."
        )
    with open(cfg_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    project_root = cfg_path.parent
    data["_project_root"] = str(project_root)
    data["unity_project_path"] = expand_env(data.get("unity_project_path", ""))
    data["unity_path"] = expand_env(data.get("unity_path", ""))
    return data


def resolve_path(config, key):
    """Resolve a config path entry relative to the project root."""
    root = Path(config["_project_root"])
    return (root / config[key]).resolve()
