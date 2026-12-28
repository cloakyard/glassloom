FROM python:3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a
RUN apt-get update \
    && apt-get install -y --no-install-recommends mesa-vulkan-drivers libvulkan1 libegl1 libxkbcommon0 \
    && rm -rf /var/lib/apt/lists/*
RUN python -m pip install --no-cache-dir wgpu==0.33.0 numpy==2.5.5 Pillow==13.0.0
ENV XDG_RUNTIME_DIR=/tmp WGPU_BACKEND_TYPE=Vulkan PYTHONDONTWRITEBYTECODE=1
# Mesa 25's fast RGBA8 sampler on arm64 truncates half-texel averages
# before shading. Keep fractional samples for this offscreen reference.
ENV GALLIVM_PERF=no_aos_sampling
WORKDIR /study
CMD ["python", "scripts/check_wgsl.py"]
