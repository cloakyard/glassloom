"""Read the pinned inputs of Glassloom's two validation images."""
import re

DOCKERFILES = ("ports/linux/Dockerfile", "scripts/vulkan.Dockerfile")
DIGEST = r"sha256:[0-9a-f]{64}"


def container_pins(path, text):
    """Fail if an image or a required pin disappears from the audit."""
    repo = {"ports/linux/Dockerfile": "rust", "scripts/vulkan.Dockerfile": "python"}[str(path)]
    image = re.search(rf"^FROM ({repo}:[\w.-]+)@({DIGEST})$", text, re.M)
    if not image:
        raise ValueError(f"{path} needs a {repo} tag and SHA-256 digest")
    yield "image", *image.groups(), path
    if repo == "rust":
        toolchain = re.search(r"^ENV RUSTUP_TOOLCHAIN=(\d+\.\d+\.\d+)$", text, re.M)
        if not toolchain:
            raise ValueError(f"{path} needs an exact RUSTUP_TOOLCHAIN version")
        yield "rust", "Rust stable", toolchain[1], path
        return

    packages = set()
    for args in re.findall(r"^RUN python -m pip install (.+)$", text.replace("\\\n", " "), re.M):
        for spec in args.split():
            if spec == "--no-cache-dir":
                continue
            pin = re.fullmatch(r"([\w.-]+)==(\d+(?:\.\d+)+)", spec)
            if not pin:
                raise ValueError(f"{path} needs an exact stable version for {spec}")
            packages.add(pin[1].lower())
            yield "pip", *pin.groups(), path
    missing = {"wgpu", "numpy", "pillow"} - packages
    if missing:
        raise ValueError(f"{path} missing pins for {', '.join(sorted(missing))}")
