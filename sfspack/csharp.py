"""Compiles a bundle's .cs files into a standalone CodeAssembly DLL using the .NET SDK,
so shader-pack behavior code can ship inside the .pack itself and be loaded at runtime via
Assembly.Load — without ever being compiled into the main mod.
"""
import shutil
import subprocess
from pathlib import Path

CSPROJ_TEMPLATE = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>{target_framework}</TargetFramework>
    <LangVersion>latest</LangVersion>
    <ImplicitUsings>false</ImplicitUsings>
    <Nullable>enable</Nullable>
    <AssemblyName>{assembly_name}</AssemblyName>
    <EnableDefaultCompileItems>false</EnableDefaultCompileItems>
    <GenerateAssemblyInfo>false</GenerateAssemblyInfo>
  </PropertyGroup>
  <ItemGroup>
{compile_items}
  </ItemGroup>
  <ItemGroup>
{references}
  </ItemGroup>
</Project>
"""


class CodeAssemblyNotConfigured(RuntimeError):
    pass


def _dotnet_available():
    return shutil.which("dotnet") is not None


def compile_code_assembly(config, bundle, work_dir):
    """Returns Path to the compiled DLL, or None if the bundle has no .cs files."""
    cs_files = bundle.get("cs_files") or []
    if not cs_files:
        return None

    if not _dotnet_available():
        raise CodeAssemblyNotConfigured(
            f"Bundle '{bundle['label']}' has .cs files but the 'dotnet' CLI was not found on PATH."
        )

    ca_config = config.get("code_assembly") or {}
    dependencies_path = ca_config.get("dependencies_path")
    if not dependencies_path:
        raise CodeAssemblyNotConfigured(
            "Bundle has .cs files but 'code_assembly.dependencies_path' is not set in "
            "pack.config.json (folder containing UnityEngine.dll, Assembly-CSharp.dll, etc.)."
        )

    root = Path(config["_project_root"])
    dependencies_path = (root / dependencies_path).resolve()
    if not dependencies_path.is_dir():
        raise CodeAssemblyNotConfigured(f"code_assembly.dependencies_path not found: {dependencies_path}")

    target_framework = ca_config.get("target_framework", "netstandard2.1")
    assembly_name = f"{bundle['label']}_code"

    references = [str(p) for p in dependencies_path.glob("*.dll")]
    mod_assembly_path = ca_config.get("mod_assembly_path")
    if mod_assembly_path:
        mod_assembly_path = (root / mod_assembly_path).resolve()
        if not mod_assembly_path.is_file():
            raise CodeAssemblyNotConfigured(
                f"code_assembly.mod_assembly_path does not exist: {mod_assembly_path}\n"
                "Build and deploy the main mod first so this CodeAssembly can reference its "
                "base classes (ShaderModule, ShaderPackBase, etc.)."
            )
        references.append(str(mod_assembly_path))

    proj_dir = Path(work_dir) / f"{bundle['label']}_codeasm"
    if proj_dir.exists():
        shutil.rmtree(proj_dir)
    proj_dir.mkdir(parents=True)

    compile_items = "\n".join(f'    <Compile Include="{f}" />' for f in cs_files)
    reference_items = "\n".join(
        f'    <Reference Include="{Path(r).stem}"><HintPath>{r}</HintPath></Reference>'
        for r in references
    )

    csproj_content = CSPROJ_TEMPLATE.format(
        target_framework=target_framework,
        assembly_name=assembly_name,
        compile_items=compile_items,
        references=reference_items,
    )
    csproj_path = proj_dir / f"{assembly_name}.csproj"
    csproj_path.write_text(csproj_content, encoding="utf-8")

    proc = subprocess.run(
        ["dotnet", "build", str(csproj_path), "-c", "Release", "-o", str(proj_dir / "out"),
         "--nologo", "-v", "quiet"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Compiling CodeAssembly for bundle '{bundle['label']}' failed:\n{proc.stdout}\n{proc.stderr}"
        )

    dll_path = proj_dir / "out" / f"{assembly_name}.dll"
    if not dll_path.is_file():
        raise RuntimeError(f"CodeAssembly build for '{bundle['label']}' did not produce {dll_path}")

    return dll_path
