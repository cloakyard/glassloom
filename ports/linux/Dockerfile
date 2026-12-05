FROM rust:1-trixie@sha256:81a87d0b3d296888fc77f27fa8cd09a17b211a77f029254cbd6e67d148ec4539
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    clang cmake libclang-dev pkg-config libvulkan-dev mesa-vulkan-drivers vulkan-tools \
    libxkbcommon-dev libxkbcommon-x11-dev libwayland-dev libfontconfig-dev libfreetype6-dev libasound2-dev libssl-dev \
    libxcb1-dev libxcb-xkb-dev libxcb-xinput-dev libx11-xcb-dev libx11-dev libzstd-dev libudev-dev \
    xvfb xauth openbox xdotool imagemagick sway grim wtype jq dbus-x11 fonts-dejavu-core python3 python3-numpy python3-pil lld \
    && rm -rf /var/lib/apt/lists/*
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    xdg-desktop-portal-gtk gsettings-desktop-schemas dconf-gsettings-backend python3-gi gir1.2-gtk-3.0 at-spi2-core gir1.2-atspi-2.0 \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home runner
