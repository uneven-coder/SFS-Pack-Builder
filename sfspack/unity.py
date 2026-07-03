"""Bridge to invoke Unity in batch mode for the one step that cannot be Unity-independent:
compiling raw assets into AssetBundle binaries. Everything else in this tool is pure Python.
"""
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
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

    def _copy_one(src_file):
        src_file = Path(src_file)
        rel = src_file.relative_to(bundle_root)
        dest = import_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dest)

    if len(bundle["files"]) > 1:
        with ThreadPoolExecutor(max_workers=min(8, len(bundle["files"]))) as pool:
            list(pool.map(_copy_one, bundle["files"]))
    else:
        for src_file in bundle["files"]:
            _copy_one(src_file)

    meta = resolve_pack_metadata(config, bundle)
    (import_root / "_sfspack_meta.json").write_text(json.dumps(meta), encoding="utf-8")

    return import_root


def run_all_bundle_builds(config, bundles, platforms, cache_dir):
    """Invoke Unity batchmode ONCE to build every discovered bundle for every requested
    platform, instead of once per (bundle, platform) pair.

    Unity's batchmode startup (project load, package resolution, domain reload) dominates
    build time far more than the actual asset-bundle compilation does, so the single most
    impactful optimization is minimizing the number of times Unity is launched at all.

    Returns dict[label] -> dict[platform] -> Path to the raw built bundle binary, or None.
    """
    buildable = [b for b in bundles if b.get("files")]
    results = {b["label"]: {} for b in bundles}
    if not buildable:
        return results

    unity_exe = resolve_unity_path(config)
    unity_project_path = config.get("unity_project_path")
    if not unity_project_path or not Path(unity_project_path).is_dir():
        raise UnityNotConfigured(
            "No valid 'unity_project_path' configured. Point it at the Unity/Modding Toolkit "
            "project that contains your assets (see README for editor script setup)."
        )

    def _import(bundle):
        return bundle, import_bundle_assets(unity_project_path, bundle, config)

    if len(buildable) > 1:
        with ThreadPoolExecutor(max_workers=min(8, len(buildable))) as pool:
            imported = list(pool.map(_import, buildable))
    else:
        imported = [_import(b) for b in buildable]

    manifest_bundles = []
    for bundle, import_root in imported:
        manifest_bundles.append({
            "label": bundle["label"],
            "import_prefix": import_root.relative_to(Path(unity_project_path).resolve()).as_posix() + "/",
        })

    manifest_platforms = []
    platform_out_dirs = {}
    for platform in platforms:
        target = PLATFORM_TARGETS.get(platform)
        if target is None:
            raise ValueError(f"Unknown platform '{platform}'. Valid: {list(PLATFORM_TARGETS)}")
        out_dir = Path(cache_dir) / platform
        out_dir.mkdir(parents=True, exist_ok=True)
        platform_out_dirs[platform] = out_dir
        manifest_platforms.append({"target": target, "output_dir": str(out_dir.resolve())})

    manifest_path = Path(cache_dir) / "sfspack_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps({"bundles": manifest_bundles, "platforms": manifest_platforms}),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["SFSPACK_MANIFEST"] = str(manifest_path.resolve())

    log_path = Path(cache_dir) / "unity_build.log"
    cmd = [
        unity_exe,
        "-batchmode", "-nographics", "-quit",
        "-projectPath", str(Path(unity_project_path).resolve()),
        "-executeMethod", EDITOR_SCRIPT_METHOD,
        "-logFile", str(log_path.resolve()),
    ]

    proc = subprocess.run(cmd, env=env)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Unity build failed (exit {proc.returncode}). See log: {log_path}"
        )

    for bundle in buildable:
        label = bundle["label"]
        for platform in platforms:
            bundle_file = platform_out_dirs[platform] / label
            results[label][platform] = bundle_file if bundle_file.is_file() else None

    return results
