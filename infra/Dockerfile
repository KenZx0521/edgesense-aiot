FROM ghcr.io/astral-sh/uv:0.10.9@sha256:10902f58a1606787602f303954cea099626a4adb02acbac4c69920fe9d278f82 AS uv
FROM ubuntu:24.04@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18 AS base

RUN apt-get -o Acquire::Retries=3 update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    build-essential ca-certificates ccache cmake curl device-tree-compiler dfu-util file \
    g++-multilib gcc-multilib git gperf jq less libmagic1 libsdl2-dev ninja-build openssl \
    python3-dev python3-tk python3-venv unzip wget xz-utils zstd \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/
ENV UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1
WORKDIR /opt/app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked && uv pip check

FROM base AS firmware
COPY firmware/requirements.lock /opt/fw.lock
RUN uv venv --python /usr/bin/python3.12 /opt/fw && \
    uv pip sync --python /opt/fw/bin/python --require-hashes /opt/fw.lock && \
    uv pip check --python /opt/fw/bin/python
ENV PATH="/opt/fw/bin:${PATH}" VIRTUAL_ENV=/opt/fw
WORKDIR /opt/rtos
COPY firmware/west.yml firmware/
RUN west init -l firmware && west update --narrow -o=--depth=1 && \
    git -C zephyr fetch --depth=1 origin tag v4.5.0 && \
    test "$(git -C zephyr describe --tags --exact-match)" = v4.5.0 && \
    test "$(git -C zephyr rev-parse HEAD)" = 41d10b59730406bbab4ca9f1fbbe9e96aafb4966 && \
    test "$(cat zephyr/SDK_VERSION)" = 1.0.1 && \
    west manifest --freeze > /opt/west-frozen.yml && \
    for repo in zephyr modules/hal/*; do git config --system --add safe.directory "/opt/rtos/$repo"; done
ENV ZEPHYR_BASE=/opt/rtos/zephyr ZEPHYR_SDK_INSTALL_DIR=/opt/zephyr-sdk-1.0.1
COPY firmware/sdk.sha256 /opt/sdk.sha256
RUN --mount=type=bind,source=.phase0,target=/archives \
    cd /archives && sha256sum -c /opt/sdk.sha256 && \
    tar xf zephyr-sdk-*_minimal.tar.xz -C /opt && \
    mkdir -p "$ZEPHYR_SDK_INSTALL_DIR/gnu" && \
    tar xf toolchain_gnu_*_arm-zephyr-eabi.tar.xz -C "$ZEPHYR_SDK_INSTALL_DIR/gnu" && \
    "$ZEPHYR_SDK_INSTALL_DIR/setup.sh" -h
# west otherwise tries to write this on the first build as the host UID.
RUN west config zephyr.base zephyr
ENV HOME=/tmp XDG_CACHE_HOME=/tmp
WORKDIR /work
