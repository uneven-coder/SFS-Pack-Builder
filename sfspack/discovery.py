"""SDK-style implicit file discovery for pack assets.

Convention, no manual listing required:
  assets/
    <bundle_name>/        -> one asset bundle, label = folder name
      pack_meta.json       -> optional, overrides display name/author/etc for this bundle
      icon.png              -> optional, used as the bundle's PackData icon
      ... any unity asset files (prefabs, textures, materials, etc.)

Folders/files starting with "." or "_" are ignored (mirrors common SDK conventions).
"""
import json
from pathlib import Path

IGNORED_PREFIXES = (".", "_")

# .cs files alongside shader assets are NOT Unity assets and must not be imported into the
# Unity project for AssetBundle building. Instead they're compiled separately (see csharp.py)
# into a standalone CodeAssembly DLL embedded in the .pack, so a shader pack can ship its own
# behavior code without ever being compiled into the main mod — the mod loads it dynamically
# via Assembly.Load at runtime (see ShaderPackLoader), even for shaders nobody on the mod team
# has seen before.
CODE_EXTENSIONS = (".cs",)


def _is_ignored(name):
    return name.startswith(IGNORED_PREFIXES)


def discover_bundles(assets_folder):
    """Return a list of dicts describing each implicitly discovered bundle."""
    assets_folder = Path(assets_folder)
    bundles = []
    if not assets_folder.is_dir():
        return bundles

    for entry in sorted(assets_folder.iterdir()):
        if not entry.is_dir() or _is_ignored(entry.name):
            continue

        meta_path = entry / "pack_meta.json"
        meta = {}
        if meta_path.is_file():
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

        icon_path = None
        for candidate in ("icon.png", "icon.jpg"):
            p = entry / candidate
            if p.is_file():
                icon_path = str(p)
                break

        all_files = [
            p for p in entry.rglob("*")
            if p.is_file() and not any(_is_ignored(part) for part in p.relative_to(entry).parts)
            and p.name not in ("pack_meta.json",)
        ]

        files = [str(p) for p in all_files if p.suffix.lower() not in CODE_EXTENSIONS]
        cs_files = [str(p) for p in all_files if p.suffix.lower() in CODE_EXTENSIONS]

        bundles.append({
            "label": entry.name,
            "path": str(entry),
            "meta": meta,
            "icon": icon_path,
            "files": files,
            "cs_files": cs_files,
        })

    return bundles
