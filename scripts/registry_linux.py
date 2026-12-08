"""Build a disposable Linux package workspace from the pinned standalone installer."""
import json
from pathlib import Path
import shutil
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def value(item):
    """Encode the scalar, list and inline dependency tables in the pinned manifests."""
    if isinstance(item, dict):
        return "{ " + ", ".join(f"{json.dumps(k)} = {value(v)}" for k, v in item.items()) + " }"
    return json.dumps(item, ensure_ascii=False)


def manifest(path, tables):
    path.write_text("".join(f"[{name}]\n" + "".join(f"{json.dumps(k)} = {value(v)}\n"
                    for k, v in table.items()) + "\n" for name, table in tables.items()))


def registry_dep(dep):
    # Preserve upstream's versioned registry fallbacks. wgpu has only a Git
    # revision in Zed. Its released successor requires the patch applied below.
    if not isinstance(dep, dict) or "git" not in dep:
        return dep
    dep = {k: v for k, v in dep.items() if k not in ("git", "rev")}
    if "version" not in dep:
        raise ValueError(f"Missing registry fallback for {dep}")
    return dep


def stage_linux(source, work):
    zed = source / "zed-linux"
    workspace = tomllib.loads((zed / "Cargo.toml").read_text())["workspace"]
    upstream = workspace["dependencies"]
    lib = tomllib.loads((source / "Cargo.toml").read_text())["package"]
    version = lib["version"]
    crates = work / "crates"
    # Include the nested derive macro as an independent, non-overlapping package.
    paths = {p.parent.name: p.parent for p in (zed / "crates").rglob("Cargo.toml")}
    names = {name: "glassloom-" + name.replace("_", "-") for name in paths}
    deps = {name: dict(upstream[name], package=package, path=f"crates/{name}", version="=" + version)
            for name, package in names.items()}
    for name, path in paths.items():
        dst = crates / name
        dst.mkdir(parents=True)
        for asset in ("src", "resources", "build.rs", "gpui_shared_string.rs"):
            item = path / asset
            if item.is_dir():
                shutil.copytree(item, dst / asset)
            elif item.is_file():
                shutil.copy(item, dst)
        shutil.copy(zed / "LICENSE-APACHE", dst)
        (dst / "README.md").write_text(
            f"# {names[name]}\n\nModified {name} from Zed Industries and contributors "
            f"at {(zed / '.liquid-glass-revision').read_text().strip()}, under Apache-2.0. "
            "This Glassloom preview changes packaging, window handling, accessibility and rendering.\n")
        original = tomllib.loads((path / "Cargo.toml").read_text())
        package = original["package"]
        if package["name"] != name or package["license"] != "Apache-2.0":
            raise ValueError(f"Unexpected Zed package {name}")
        tables = {
            "package": dict(name=names[name], version=version, edition=workspace["package"]["edition"],
                            license=package["license"], repository=lib["repository"],
                            description=f"Glassloom Linux preview of Zed {name}"),
            "lib": dict(original.get("lib", {}), name=name),
            "features": original.get("features", {}),
        }
        # Benchmarks and their private editor crates are outside the runtime.
        if name == "gpui":
            tables["features"]["bench-support"].remove("dep:bench_metrics")
            tables["features"]["test-support"].remove("bench_metrics?/test-support")
        sections = [("", original)] + [(f'target.{json.dumps(target)}.', spec)
                                        for target, spec in original.get("target", {}).items()]
        for prefix, spec in sections:
            for kind in ("dependencies", "build-dependencies"):
                if kind not in spec:
                    continue
                direct = spec[kind]
                direct.pop("bench_metrics", None)
                for key, item in direct.items():
                    if isinstance(item, dict) and item.get("workspace"):
                        dep = upstream[key]
                        if key in names:
                            continue
                        if key == "wgpu":
                            dep = {"version": "=31.0.1", "default-features": False}
                        elif isinstance(dep, dict) and "path" in dep:
                            raise ValueError(f"Unpackaged workspace dependency {key}")
                        deps[key] = registry_dep(dep)
                tables[prefix+kind] = {key: registry_dep(v) for key, v in direct.items()}
        manifest(dst / "Cargo.toml", tables)
    subprocess.run(["patch", "-f", "-F0", "-p1", "-i", ROOT / "patches/zed-linux-registry-wgpu31.patch"],
                   cwd=crates / "gpui_wgpu/src", check=True)
    dst = crates / "glassloom"
    shutil.copytree(source, dst, ignore=shutil.ignore_patterns("zed-linux"))
    lib.pop("publish")
    lib["description"] = "Glassloom surfaces and controls for Linux"
    manifest(dst / "Cargo.toml", {"package": lib, "dependencies": {
        "gpui": {"workspace": True, "default-features": True},
        "gpui_linux": {"workspace": True, "default-features": True},
    }})
    with (dst / "src/lib.rs").open("a") as f:
        f.write("\n/// Linux application startup for the packaged preview.\npub use gpui_linux;\n")
    manifest(work / "Cargo.toml", {"workspace": {"resolver": "3", "members": ["crates/*"]},
                                   "workspace.dependencies": deps})
    return version, ["glassloom", *sorted(names.values())]
