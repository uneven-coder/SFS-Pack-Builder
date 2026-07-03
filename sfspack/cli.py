"""sfspack — command-line tool for building SFS mod packs.

Commands:
  sfspack init <project_name>   Scaffold a new pack project.
  sfspack build [path]          Compile discovered bundles into a .pack file.
"""
import argparse
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import config as cfg
from . import csharp
from . import discovery
from . import packfile
from . import unity

TEMPLATES_DIR = Path(__file__).parent / "templates"


def cmd_init(args):
    project_dir = Path.cwd() / args.project_name
    if project_dir.exists() and any(project_dir.iterdir()):
        print(f"error: '{project_dir}' already exists and is not empty", file=sys.stderr)
        return 1

    assets_dir = project_dir / "assets" / args.project_name.lower().replace(" ", "_")
    assets_dir.mkdir(parents=True, exist_ok=True)
    editor_dir = project_dir / "Editor"
    editor_dir.mkdir(parents=True, exist_ok=True)

    config_data = dict(cfg.DEFAULT_CONFIG)
    config_data["project_name"] = args.project_name
    config_data["asset_bundle_label"] = args.project_name.lower().replace(" ", "_")
    config_data["pack"] = dict(cfg.DEFAULT_CONFIG["pack"])
    config_data["pack"]["display_name"] = args.project_name

    (project_dir / cfg.CONFIG_FILENAME).write_text(
        json.dumps(config_data, indent=2), encoding="utf-8"
    )

    shutil.copy(TEMPLATES_DIR / "pack_meta.json", assets_dir / "pack_meta.json")
    shutil.copy(TEMPLATES_DIR / "BundleBuilder.cs", editor_dir / "BundleBuilder.cs")

    (project_dir / "README.md").write_text(
        f"# {args.project_name}\n\n"
        "Built with sfspack.\n\n"
        "1. Drop your part/texture/prefab assets into a folder under `assets/` — "
        "each top-level folder there becomes one asset bundle, named after the folder.\n"
        "2. Copy `Editor/BundleBuilder.cs` into your Unity (Modding Toolkit) project's "
        "`Assets/Editor/` folder.\n"
        "3. Set `unity_project_path` and `unity_path` in `pack.config.json` "
        "(or the SFS_UNITY_PROJECT / SFS_PACK_UNITY_PATH environment variables).\n"
        "4. Run `sfspack build` from this directory.\n",
        encoding="utf-8",
    )

    print(f"Initialized pack project '{args.project_name}' at {project_dir}")
    print(f"  config:  {project_dir / cfg.CONFIG_FILENAME}")
    print(f"  assets:  {assets_dir}")
    print(f"  editor:  {editor_dir / 'BundleBuilder.cs'} (copy into your Unity project)")
    return 0


def cmd_build(args):
    try:
        config = cfg.load_config(args.path)
    except FileNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    assets_folder = cfg.resolve_path(config, "assets_folder")
    output_folder = cfg.resolve_path(config, "output_folder")
    cache_dir = output_folder / "_cache"

    bundles = discovery.discover_bundles(assets_folder)
    if not bundles:
        print(f"error: no bundles discovered under {assets_folder}", file=sys.stderr)
        print("  (expected one subfolder per asset bundle)", file=sys.stderr)
        return 1

    platforms = config.get("platforms", [])
    print(f"Discovered {len(bundles)} bundle(s): {', '.join(b['label'] for b in bundles)}")
    print(f"Building for platforms: {', '.join(platforms)}")

    try:
        unity.resolve_unity_path(config)
    except unity.UnityNotConfigured as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    failures = 0
    code_assemblies = {}
    skip = set()
    cs_bundles = [b for b in bundles if b.get("cs_files")]
    if cs_bundles:
        print(f"Compiling {len(cs_bundles)} CodeAssembly bundle(s) in parallel...")
        with ThreadPoolExecutor(max_workers=len(cs_bundles)) as pool:
            future_to_bundle = {
                pool.submit(csharp.compile_code_assembly, config, bundle, cache_dir): bundle
                for bundle in cs_bundles
            }
            for future in as_completed(future_to_bundle):
                bundle = future_to_bundle[future]
                label = bundle["label"]
                try:
                    code_assemblies[label] = future.result()
                    print(f"[{label}] code assembly: {code_assemblies[label]}")
                except (csharp.CodeAssemblyNotConfigured, RuntimeError) as e:
                    print(f"[{label}] error: {e}", file=sys.stderr)
                    failures += 1
                    skip.add(label)

    buildable_bundles = [b for b in bundles if b["label"] not in skip]

    print(f"\nBuilding all bundle(s)...")
    try:
        all_built = unity.run_all_bundle_builds(config, buildable_bundles, platforms, cache_dir)
    except (unity.UnityNotConfigured, RuntimeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    for bundle in buildable_bundles:
        label = bundle["label"]
        code_assembly_path = code_assemblies.get(label)
        built = all_built.get(label, {})

        if not bundle.get("files") and not code_assembly_path:
            print(f"[{label}] error: bundle has no asset files and no .cs files — nothing to build", file=sys.stderr)
            failures += 1
            continue

        missing = [p for p, path in built.items() if path is None]
        if missing and bundle.get("files"):
            print(f"[{label}] warning: no bundle output for platform(s): {', '.join(missing)}")

        out_path = output_folder / f"{label}.pack"
        packfile.write_pack_file(out_path, built, code_assembly_path=code_assembly_path)
        print(f"[{label}] wrote {out_path}")

    if failures:
        print(f"\n{failures} bundle(s) failed to build.", file=sys.stderr)
        return 1

    print(f"\nDone. Pack files in {output_folder}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sfspack", description="Build SFS mod packs.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Scaffold a new pack project")
    p_init.add_argument("project_name", help="Name of the new pack project folder")
    p_init.set_defaults(func=cmd_init)

    p_build = sub.add_parser("build", help="Build pack file(s) from the discovered assets")
    p_build.add_argument("path", nargs="?", default=None,
                          help="Project directory or any subdirectory (default: cwd)")
    p_build.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
