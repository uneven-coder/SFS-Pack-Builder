# sfspack

A small CLI tool for building Spaceflight Simulator `.pack` mod files.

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
  directory, the same way git finds `.git`. It holds settings only: no asset lists:
  - `assets_folder`:        where bundle folders live
  - `output_folder`:        where built `.pack` files are written
  - `asset_bundle_label`:   default bundle name
  - `unity_project_path`:   where to find Unity for the one step that requires it 
    - supports `${ENV_VAR}` expansion, or set `SFS_UNITY_PROJECT` /
    `SFS_PACK_UNITY_PATH` directly
  - `platforms`: which platform binaries to build

- **Implicit asset discovery**: every top-level folder under `assets/` is automatically
  treated as one asset bundle, named after the folder. Drop an optional `pack_meta.json`
  in a bundle folder to set its display name/author/version/description; drop an
  `icon.png` for its icon.

- **Unity independence**: everything except the actual AssetBundle compilation
  (scaffolding, config, discovery, and assembling the final `.pack` JSON envelope) is
  pure Python with no Unity dependency. The one unavoidable step: turning raw assets
  into Unity AssetBundle binaries: shells out to Unity in batch mode via the configured
  `unity_path`, running `Editor/BundleBuilder.cs` (copy this into your Unity/Modding
  Toolkit project's `Assets/Editor/` folder once per project).

- **Output**: one `<bundle_label>.pack` file per discovered bundle, containing
  base64-encoded per-platform AssetBundle binaries: matching the format the SFS runtime
  loads from `Mods/Custom_Assets/Parts/`.

## Example

> i have truncated `Spaceflight Simulator Game` to `sfs` for readability in the paths below.

```JSON
{
  "project_name": "Shaders",
  "assets_folder": "assets",
  "output_folder": "C:\\Program Files (x86)\\Steam\\...\\sfs\\Mods\\Custom_Assets\\Parts",
  "asset_bundle_label": "shaders", 
  // |- this is what the game will see as the bundle name, 
  //    and what you will use in your mod's `pack_meta.json` to reference it

  "unity_project_path": "C:\\Users\\...\\Spaceflight-Simulator--ModdingToolkit-main\\Modding Toolkit", 
  // |- change to your unity project path

  "unity_path": "C:\\Program Files\\Unity\\Hub\\Editor\\6000.1.17f1\\Editor\\Unity.exe", 
  // |- change to your unity version

  "platforms": ["windows"], // , "mac", "android", "ios"
  "code_assembly": {
    "dependencies_path": "..\\dependacies", 
    // |- this is the folder where dependacys like `ui-tools.dll` and `assembly-csharp.dll` are located, 
    //    relative to the `pack.config.json` file

    "mod_assembly_path": "C:\\Program Files (x86)\\Steam\\...\\sfs\\Mods\\sfs-shaders\\sfs-shaders.dll", 
    // your mod path, this is used to compile the code assembly into the partpacks

    "target_framework": "netstandard2.1"
  },


  "pack": {
    "display_name": "Shaders",
    "author": "Cratior",
    "version": "1.0.0",
    "description": "Adds required shaders.",
    "show_icon": false,
    "icon": "icon.png"
  }
}

```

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
