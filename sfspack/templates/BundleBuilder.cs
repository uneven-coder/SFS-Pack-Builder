// SFS Pack Builder — Unity Editor bridge script.
// Copy this file into your Unity/Modding Toolkit project under Assets/Editor/.
// `sfspack build` invokes Unity batchmode with -executeMethod SFSPackBuilder.Editor.BundleBuilder.Build
// and passes parameters via environment variables (set by the Python CLI):
//   SFSPACK_LABEL       - asset bundle label to build
//   SFSPACK_OUTPUT_DIR  - absolute folder to write the built bundle binary into
//   SFSPACK_TARGET      - Unity BuildTarget enum name (e.g. StandaloneWindows64)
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

    public static class BundleBuilder
    {
        public static void Build()
        {
            string label = Environment.GetEnvironmentVariable("SFSPACK_LABEL");
            string outputDir = Environment.GetEnvironmentVariable("SFSPACK_OUTPUT_DIR");
            string targetName = Environment.GetEnvironmentVariable("SFSPACK_TARGET");

            if (string.IsNullOrEmpty(label) || string.IsNullOrEmpty(outputDir) || string.IsNullOrEmpty(targetName))
                throw new Exception("SFSPACK_LABEL, SFSPACK_OUTPUT_DIR and SFSPACK_TARGET must be set.");

            BuildTarget target = (BuildTarget)Enum.Parse(typeof(BuildTarget), targetName);

            Directory.CreateDirectory(outputDir);

            // sfspack copies the bundle's source files into Assets/_SFSPackBuilder/<label>/
            // before invoking this script (see sfspack/unity.py: import_bundle_assets), since
            // AssetDatabase only sees assets that already live inside the Unity project.
            string importPrefix = $"Assets/_SFSPackBuilder/{label}/";

            CreatePackDataAsset(importPrefix, label);
            AssetDatabase.Refresh();

            string[] candidatePaths = AssetDatabase.GetAllAssetPaths()
                .Where(p => p.Replace('\\', '/').StartsWith(importPrefix, StringComparison.OrdinalIgnoreCase))
                .Where(p => !p.EndsWith("_sfspack_meta.json", StringComparison.OrdinalIgnoreCase))
                .ToArray();

            if (candidatePaths.Length == 0)
                throw new Exception($"No assets found under '{importPrefix}' — nothing to build for bundle '{label}'.");

            foreach (string path in candidatePaths)
            {
                AssetImporter importer = AssetImporter.GetAtPath(path);
                if (importer != null)
                    importer.SetAssetBundleNameAndVariant(label, "");
            }

            string relativeOutputPath = GetRelativePath(outputDir);
            BuildPipeline.BuildAssetBundles(relativeOutputPath, BuildAssetBundleOptions.None, target);

            // Unity writes <outputDir>/<label> for the bundle itself, plus <label>.manifest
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
