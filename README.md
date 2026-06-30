# sfspack

A small, Unity-independent CLI for building Spaceflight Simulator `.pack` mod files.

Inspired by npm-style installers: `init` scaffolds a project, `build` compiles it.
Asset discovery is implicit (SDK-style) — no manual file lists in config, just folder
conventions.

## Install

```
pip install -e .
```

## Usage

```
sfspack init MyPartsPack
cd MyPartsPack
sfspack build
```

## How it works

- **Project config** (`pack.config.json`) is discovered by walking up from the current
  directory, the same way git finds `.git`. It holds settings only — no asset lists:
  - `assets_folder` — where bundle folders live
  - `output_folder` — where built `.pack` files are written
  - `asset_bundle_label` — default bundle name
  - `unity_project_path` / `unity_path` — where to find Unity for the one step that
    requires it (supports `${ENV_VAR}` expansion, or set `SFS_UNITY_PROJECT` /
    `SFS_PACK_UNITY_PATH` directly)
  - `platforms` — which platform binaries to build

- **Implicit asset discovery**: every top-level folder under `assets/` is automatically
  treated as one asset bundle, named after the folder. Drop an optional `pack_meta.json`
  in a bundle folder to set its display name/author/version/description; drop an
  `icon.png` for its icon. No file needs to be registered anywhere.

- **Unity independence**: everything except the actual AssetBundle compilation
  (scaffolding, config, discovery, and assembling the final `.pack` JSON envelope) is
  pure Python with no Unity dependency. The one unavoidable step — turning raw assets
  into Unity AssetBundle binaries — shells out to Unity in batch mode via the configured
  `unity_path`, running `Editor/BundleBuilder.cs` (copy this into your Unity/Modding
  Toolkit project's `Assets/Editor/` folder once per project).

- **Output**: one `<bundle_label>.pack` file per discovered bundle, containing
  base64-encoded per-platform AssetBundle binaries — matching the format the SFS runtime
  loads from `Mods/Custom_Assets/Parts/`.

## Project layout (after `init`)

```
MyPartsPack/
  pack.config.json
  assets/
    my_parts_pack/
      pack_meta.json
      icon.png            (optional)
      ... your Unity assets ...
  Editor/
    BundleBuilder.cs       (copy into your Unity project's Assets/Editor/)
  README.md
```
