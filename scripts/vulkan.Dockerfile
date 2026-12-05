FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN apt-get update \
    && apt-get install -y --no-install-recommends mesa-vulkan-drivers libvulkan1 libegl1 libxkbcommon0 \
    && rm -rf /var/lib/apt/lists/*
RUN python -m pip install --no-cache-dir wgpu==0.33.0 numpy==2.5.5 Pillow==13.0.0
ENV XDG_RUNTIME_DIR=/tmp WGPU_BACKEND_TYPE=Vulkan PYTHONDONTWRITEBYTECODE=1
WORKDIR /study
CMD ["python", "scripts/check_wgsl.py"]
