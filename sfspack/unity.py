"""Bridge to invoke Unity in batch mode for the one step that cannot be Unity-independent:
compiling raw assets into AssetBundle binaries. Everything else in this tool is pure Python.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

PLATFORM_TARGETS = {
    "windows": "StandaloneWindows64",
    "mac": "StandaloneOSX",
    "android": "Android",
    "ios": "iOS",
}

EDITOR_SCRIPT_CLASS = "SFSPackBuilder.Editor.BundleBuilder"
EDITOR_SCRIPT_METHOD = f"{EDITOR_SCRIPT_CLASS}.Build"


class UnityNotConfigured(RuntimeError):
    pass


def resolve_unity_path(config):
    path = config.get("unity_path") or os.environ.get("SFS_PACK_UNITY_PATH")
    if not path:
        raise UnityNotConfigured(
            "No Unity executable configured. Set 'unity_path' in pack.config.json "
            "or the SFS_PACK_UNITY_PATH environment variable."
        )
    resolved = shutil.which(path) or path
    if not Path(resolved).exists():
        raise UnityNotConfigured(f"Configured Unity path does not exist: {resolved}")
    return resolved


def resolve_pack_metadata(config, bundle):
    """Merge project-level pack.config.json 'pack' defaults with a bundle's own pack_meta.json
    overrides (display_name/author/version/description/show_icon). Bundle-level values win.
    """
    merged = dict(config.get("pack") or {})
    merged.update(bundle.get("meta") or {})
    return {
        "display_name": merged.get("display_name", bundle["label"]),
        "author": merged.get("author", ""),
        "version": merged.get("version", "1.0.0"),
        "description": merged.get("description", ""),
        "show_icon": bool(merged.get("show_icon", False)) and bundle.get("icon") is not None,
        "icon_file": Path(bundle["icon"]).name if bundle.get("icon") else None,
    }


def import_bundle_assets(unity_project_path, bundle, config):
    """Copy a discovered bundle's source files into the Unity project so AssetDatabase can see
    them. Mirrors the bundle's folder name under Assets/_SFSPackBuilder/<label>/ so BundleBuilder.cs
    can match them by path. Also drops a resolved pack-metadata JSON there, which BundleBuilder.cs
    uses to create/update a ModLoader.PackData asset and include it in the bundle (mirroring the
    official Modding Toolkit Builder.cs, which requires one PackData asset per pack for the game's
    mod menu to show a name/author/version/description/icon). Returns the import folder path.
    """
    import_root = Path(unity_project_path) / "Assets" / "_SFSPackBuilder" / bundle["label"]
    if import_root.exists():
        shutil.rmtree(import_root)
    import_root.mkdir(parents=True, exist_ok=True)

    bundle_root = Path(bundle["path"])
    for src_file in bundle["files"]:
        src_file = Path(src_file)
        rel = src_file.relative_to(bundle_root)
        dest = import_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dest)

    meta = resolve_pack_metadata(config, bundle)
    (import_root / "_sfspack_meta.json").write_text(json.dumps(meta), encoding="utf-8")

    return import_root


def run_bundle_build(config, bundle, platforms, cache_dir):
    """Invoke Unity batchmode to build one discovered bundle for each requested platform.

    Returns dict[platform] -> Path to the raw built bundle binary, or None if it wasn't produced.
    """
    bundle_label = bundle["label"]
    if not bundle.get("files"):
        # Code-only bundle (e.g. a shader pack shipping only a CodeAssembly): nothing for
        # Unity to build, the .pack will carry CodeAssembly bytes only.
        return {}

    unity_exe = resolve_unity_path(config)
    unity_project_path = config.get("unity_project_path")
    if not unity_project_path or not Path(unity_project_path).is_dir():
        raise UnityNotConfigured(
            "No valid 'unity_project_path' configured. Point it at the Unity/Modding Toolkit "
            "project that contains your assets (see README for editor script setup)."
        )

    import_bundle_assets(unity_project_path, bundle, config)

    results = {}
    for platform in platforms:
        target = PLATFORM_TARGETS.get(platform)
        if target is None:
            raise ValueError(f"Unknown platform '{platform}'. Valid: {list(PLATFORM_TARGETS)}")

        out_dir = Path(cache_dir) / platform
        out_dir.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        env["SFSPACK_LABEL"] = bundle_label
        env["SFSPACK_OUTPUT_DIR"] = str(out_dir.resolve())
        env["SFSPACK_TARGET"] = target

        cmd = [
            unity_exe,
            "-batchmode", "-nographics", "-quit",
            "-projectPath", str(Path(unity_project_path).resolve()),
            "-buildTarget", target,
            "-executeMethod", EDITOR_SCRIPT_METHOD,
            "-logFile", str((out_dir / "unity_build.log").resolve()),
        ]

        proc = subprocess.run(cmd, env=env)
        if proc.returncode != 0:
            raise RuntimeError(
                f"Unity build failed for platform '{platform}' (exit {proc.returncode}). "
                f"See log: {out_dir / 'unity_build.log'}"
            )

        bundle_file = out_dir / bundle_label
        results[platform] = bundle_file if bundle_file.is_file() else None

    return results
