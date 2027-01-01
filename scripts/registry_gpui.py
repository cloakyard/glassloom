"""Package the patched GPUI desktop crates once for all three native targets."""
import json
import shutil
import tomllib


def value(item):
    """Encode the scalar, list and inline dependency tables in the pinned manifests."""
    if isinstance(item, dict):
        return "{ " + ", ".join(f"{json.dumps(k)} = {value(v)}" for k, v in item.items()) + " }"
    return json.dumps(item, ensure_ascii=False)


def manifest(path, tables):
    path.write_text("".join(f"[{name}]\n" + "".join(f"{json.dumps(k)} = {value(v)}\n"
                    for k, v in table.items()) + "\n" for name, table in tables.items()),
                    encoding="utf-8")


# Only fork the patched runtime and its selector. Macros, scheduling, utilities
# and the HTTP client retain GPUI's exact published versions.
DESKTOP = ("gpui", "gpui_platform", "gpui_platform_apple", "gpui_platform_macos",
           "gpui_platform_windows", "gpui_platform_linux", "gpui_renderer_d3d11", "gpui_renderer_wgpu")


def stage_gpui(source, work):
    gpui = source / "gpui"
    workspace = tomllib.loads((gpui / "Cargo.toml").read_text(encoding="utf-8"))["workspace"]
    upstream = workspace["dependencies"]
    lib = tomllib.loads((source / "Cargo.toml").read_text(encoding="utf-8"))["package"]
    version = lib["version"]
    crates = work / "crates"
    names = {name: "glassloom-" + name.replace("_", "-") for name in DESKTOP}
    deps = {name: dict(upstream[name], package=package, version="=" + version)
            for name, package in names.items()}
    for name, package_name in names.items():
        path = gpui / upstream[name]["path"]
        dst = crates / name
        dst.mkdir(parents=True)
        for asset in ("src", "resources", "build.rs"):
            item = path / asset
            if item.is_dir():
                shutil.copytree(item, dst / asset)
            elif item.is_file():
                shutil.copy(item, dst)
        shutil.copy(gpui / "LICENSE-APACHE", dst)
        original = tomllib.loads((path / "Cargo.toml").read_text(encoding="utf-8"))
        package = original["package"]
        if (package["name"] != name or package["license"] != "Apache-2.0"
                or "=" + package["version"] != upstream["gpui"]["version"]):
            raise ValueError(f"Unexpected GPUI package {name}")
        (dst / "README.md").write_text(
            f"# {package_name}\n\nModified {name} {package['version']} from Zed Industries and contributors "
            "under Apache-2.0. Glassloom changes packaging, window handling, accessibility and rendering. "
            "Use `glassloom::gpui` and `glassloom::gpui_platform` in desktop applications.\n", encoding="utf-8")
        tables = {
            "package": dict(name=package_name, version=version, edition=workspace["package"]["edition"],
                            license=package["license"], repository=lib["repository"],
                            description=f"Glassloom desktop runtime based on {name}"),
            "lib": dict(original["lib"], name=name),
            "features": original.get("features", {}),
        }
        # The Metal header generator needs the *resolved* core's Rust types.
        # Cargo passes this path directly to dependent build scripts. A nested
        # cargo metadata invocation would search crates.io during a local install.
        if name == "gpui":
            tables["package"]["links"] = "glassloom_gpui"
            build = dst / "build.rs"
            text = build.read_text(encoding="utf-8")
            entry = 'fn main() {'
            if text.count(entry) != 1:
                raise ValueError("Unexpected GPUI build script")
            build.write_text(text.replace(entry, entry +
                '\n    println!("cargo::metadata=source_dir={}", std::env::var("CARGO_MANIFEST_DIR").unwrap());'),
                encoding="utf-8")
        if name == "gpui_platform_apple":
            build = dst / "build.rs"
            text = build.read_text(encoding="utf-8")
            first = text.index("    /// Locate the gpui crate directory")
            end = text.index("    /// To enable runtime compilation", first)
            build.write_text(text[:first] +
                '    fn find_gpui_crate_dir() -> PathBuf {\n'
                '        env::var_os("DEP_GLASSLOOM_GPUI_SOURCE_DIR").unwrap().into()\n'
                '    }\n\n' + text[end:], encoding="utf-8")
        if name == "gpui_platform":
            # Neither the iOS host nor the Rust Web host is distributed by
            # the desktop crate. Keep Cargo from resolving a second GPUI core.
            target = original["target"]
            del target['cfg(target_os = "ios")'], target['cfg(target_family = "wasm")']
            features = tables["features"]
            features["runtime_shaders"].remove("gpui_platform_ios/runtime_shaders")
            features["default"].remove("multithreaded")
            del features["multithreaded"]
        sections = [("", original)] + [(f'target.{json.dumps(target)}.', spec)
                                        for target, spec in original.get("target", {}).items()]
        for prefix, spec in sections:
            for kind in ("dependencies", "build-dependencies"):
                if kind not in spec:
                    continue
                direct = spec[kind]
                for key, item in direct.items():
                    if isinstance(item, dict) and "path" in item:
                        raise ValueError(f"Unexpected path dependency {name}/{key}")
                    if isinstance(item, dict) and item.get("workspace") and key not in deps:
                        dep = upstream[key]
                        if isinstance(dep, dict) and "path" in dep:
                            if dep.get("version") != upstream["gpui"]["version"]:
                                raise ValueError(f"Missing GPUI release pin for {key}")
                            dep = {k: v for k, v in dep.items() if k != "path"}
                        deps[key] = dep
                tables[prefix+kind] = direct
        manifest(dst / "Cargo.toml", tables)
    manifest(work / "Cargo.toml", {"workspace": {"resolver": "3", "members": ["crates/*"]},
                                   "workspace.dependencies": deps})
    return version, sorted(names.values())
