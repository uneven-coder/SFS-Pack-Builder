"""Builds the final .pack envelope (AssetBundlePack-compatible JSON) that the SFS runtime loads."""
import base64
import json
from pathlib import Path

PLATFORM_FIELD = {
    "windows": "WindowsBuild",
    "mac": "MacBuild",
    "android": "AndroidBuild",
    "ios": "IOS_Build",
}


def _b64(path):
    if path is None:
        return None
    data = Path(path).read_bytes()
    return base64.b64encode(data).decode("ascii")


def write_pack_file(output_path, platform_binaries, code_assembly_path=None):
    """platform_binaries: dict[platform] -> Path or None. Matches AssetBundlePack schema exactly."""
    envelope = {field: None for field in PLATFORM_FIELD.values()}
    for platform, path in platform_binaries.items():
        field = PLATFORM_FIELD.get(platform)
        if field is None:
            continue
        envelope[field] = _b64(path)

    envelope["CodeAssembly"] = _b64(code_assembly_path)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(envelope), encoding="utf-8")
    return output_path
