// SFS Pack Builder — Unity Editor bridge script.
// Copy this file into your Unity/Modding Toolkit project under Assets/Editor/.
// `sfspack build` invokes Unity batchmode ONCE (not once per bundle/platform — batchmode
// startup dominates build time) with -executeMethod SFSPackBuilder.Editor.BundleBuilder.Build,
// passing a manifest describing every bundle and platform to build in this single session:
//   SFSPACK_MANIFEST  - absolute path to a JSON manifest (see sfspack/unity.py: run_all_bundle_builds)
using System;
using System.IO;
using System.Linq;
using ModLoader;
using UnityEditor;
using UnityEngine;

namespace SFSPackBuilder.Editor
{
    [Serializable]
    class SfsPackMeta
    {
        public string display_name;
        public string author;
        public string version;
        public string description;
        public bool show_icon;
        public string icon_file;
    }

    [Serializable]
    class ManifestBundle
    {
        public string label;
        public string import_prefix;
    }

    [Serializable]
    class ManifestPlatform
    {
        public string target;
        public string output_dir;
    }

    [Serializable]
    class Manifest
    {
        public ManifestBundle[] bundles;
        public ManifestPlatform[] platforms;
    }

    public static class BundleBuilder
    {
        public static void Build()
        {
            string manifestPath = Environment.GetEnvironmentVariable("SFSPACK_MANIFEST");
            if (string.IsNullOrEmpty(manifestPath))
                throw new Exception("SFSPACK_MANIFEST must be set.");

            Manifest manifest = JsonUtility.FromJson<Manifest>(File.ReadAllText(manifestPath));
            if (manifest == null || manifest.bundles == null || manifest.bundles.Length == 0)
                throw new Exception("Manifest has no bundles to build.");

            // Tag every bundle's assets up front, then refresh/build once — this is what lets
            // a single BuildAssetBundles() call per platform produce all bundles at once.
            foreach (ManifestBundle b in manifest.bundles)
            {
                CreatePackDataAsset(b.import_prefix, b.label);
            }
            AssetDatabase.Refresh();

            foreach (ManifestBundle b in manifest.bundles)
            {
                string[] candidatePaths = AssetDatabase.GetAllAssetPaths()
                    .Where(p => p.Replace('\\', '/').StartsWith(b.import_prefix, StringComparison.OrdinalIgnoreCase))
                    .Where(p => !p.EndsWith("_sfspack_meta.json", StringComparison.OrdinalIgnoreCase))
                    .ToArray();

                if (candidatePaths.Length == 0)
                    throw new Exception($"No assets found under '{b.import_prefix}' — nothing to build for bundle '{b.label}'.");

                foreach (string path in candidatePaths)
                {
                    AssetImporter importer = AssetImporter.GetAtPath(path);
                    if (importer != null)
                        importer.SetAssetBundleNameAndVariant(b.label, "");
                }
            }

            foreach (ManifestPlatform p in manifest.platforms)
            {
                BuildTarget target = (BuildTarget)Enum.Parse(typeof(BuildTarget), p.target);
                Directory.CreateDirectory(p.output_dir);
                string relativeOutputPath = GetRelativePath(p.output_dir);
                BuildPipeline.BuildAssetBundles(relativeOutputPath, BuildAssetBundleOptions.None, target);
            }

            // Unity writes <outputDir>/<label> for each bundle, plus <label>.manifest
            // which sfspack ignores (the runtime only ever reads the raw bundle bytes).
        }

        // Mirrors the official Modding Toolkit's Builder.cs: the game's mod menu (ModsMenu /
        // CustomAssetsPacksLoader) reads name/author/version/description/icon from a PackData
        // asset *inside* the bundle, not from the .pack envelope. Without one, a pack loads with
        // no metadata. sfspack writes the resolved values to _sfspack_meta.json (see
        // sfspack/unity.py: resolve_pack_metadata / import_bundle_assets); this creates or
        // updates the matching PackData asset from it before the bundle is built.
        static void CreatePackDataAsset(string importPrefix, string label)
        {
            string metaPath = importPrefix + "_sfspack_meta.json";
            if (!File.Exists(metaPath))
                return;

            SfsPackMeta meta = JsonUtility.FromJson<SfsPackMeta>(File.ReadAllText(metaPath));
            if (meta == null)
                return;

            string assetPath = importPrefix + "_PackData.asset";
            PackData data = AssetDatabase.LoadAssetAtPath<PackData>(assetPath);
            bool isNew = data == null;
            if (isNew)
                data = ScriptableObject.CreateInstance<PackData>();

            data.DisplayName = meta.display_name;
            data.Author = meta.author;
            data.Version = meta.version;
            data.Description = meta.description;
            data.ShowIcon = meta.show_icon;

            if (meta.show_icon && !string.IsNullOrEmpty(meta.icon_file))
            {
                string iconPath = importPrefix + meta.icon_file;
                data.Icon = AssetDatabase.LoadAssetAtPath<Texture2D>(iconPath);
            }
            else
            {
                data.Icon = null;
            }

            if (isNew)
                AssetDatabase.CreateAsset(data, assetPath);
            else
                EditorUtility.SetDirty(data);

            AssetDatabase.SaveAssets();
        }

        static string GetRelativePath(string absolutePath)
        {
            string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            Uri rootUri = new Uri(projectRoot + Path.DirectorySeparatorChar);
            Uri targetUri = new Uri(Path.GetFullPath(absolutePath));
            return Uri.UnescapeDataString(rootUri.MakeRelativeUri(targetUri).ToString());
        }
    }
}
