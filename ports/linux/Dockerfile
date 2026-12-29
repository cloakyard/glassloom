FROM rust:1-trixie@sha256:6b610a3d7898d4531aee71ec90b7ac072f128c323e5719af8ff8a97fd1fbe663
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    clang cmake libclang-dev pkg-config libvulkan-dev mesa-vulkan-drivers vulkan-tools \
    libxkbcommon-dev libxkbcommon-x11-dev libwayland-dev libfontconfig-dev libfreetype6-dev libasound2-dev libssl-dev \
    libxcb1-dev libxcb-xkb-dev libxcb-xinput-dev libx11-xcb-dev libx11-dev libzstd-dev libudev-dev \
    xvfb xauth openbox xdotool imagemagick sway grim wtype jq dbus-x11 fonts-dejavu-core fonts-dejavu-extra python3 python3-numpy python3-pil lld \
    && rm -rf /var/lib/apt/lists/*
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    xdg-desktop-portal-gtk gsettings-desktop-schemas dconf-gsettings-backend python3-gi gir1.2-gtk-3.0 at-spi2-core gir1.2-atspi-2.0 \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home runner
# Docker's rust:1 tag can lag stable. Install once at image build time so
# rust-toolchain.toml never triggers a download in a disposable test run.
ENV RUSTUP_TOOLCHAIN=1.101.0
RUN rustup toolchain install "$RUSTUP_TOOLCHAIN" --profile minimal --component clippy,rustfmt --no-self-update
