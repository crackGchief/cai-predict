FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254 AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg HOME=/tmp OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=4 OMP_NUM_THREADS=4
WORKDIR /app
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY docker/requirements.lock ./
ARG DEVICE=cpu
RUN --mount=type=cache,target=/tmp/.cache/pip <<'SH'
set -eu
case "$DEVICE/$(dpkg --print-architecture)" in
    cpu/amd64)  torch='https://download-r2.pytorch.org/whl/cpu/torch-2.8.0%2Bcpu-cp311-cp311-manylinux_2_28_x86_64.whl#sha256=cb06175284673a581dd91fb1965662ae4ecaba6e5c357aa0ea7bb8b84b6b7eeb' ;;
    cpu/arm64)  torch='https://download-r2.pytorch.org/whl/cpu/torch-2.8.0%2Bcpu-cp311-cp311-manylinux_2_28_aarch64.whl#sha256=680129efdeeec3db5da3f88ee5d28c1b1e103b774aef40f9d638e2cce8f8d8d8' ;;
    cuda/amd64) torch='https://download-r2.pytorch.org/whl/cu126/torch-2.8.0%2Bcu126-cp311-cp311-manylinux_2_28_x86_64.whl#sha256=542cdbf042aaf5d6ddbed43cb8cd8c4df1e586bebb1338f5dcba14fa52830d3c' ;;
    *) echo "Unsupported device or architecture: $DEVICE/$(dpkg --print-architecture)" >&2; exit 1 ;;
esac
python -m pip install --only-binary=:all: --timeout 150 --retries 5 \
    --constraint requirements.lock "torch @ $torch" tabpfn numpy matplotlib
python -m pip check
SH

FROM runtime AS forecast
COPY --chmod=0644 resources/* resources/
COPY --chmod=0644 src/checkpoint.py src/
RUN python src/checkpoint.py
COPY --chmod=0644 src/*.py src/
RUN chmod 0755 resources src
USER 65532:65532
ENV FORECAST_DIR=/out FORECAST_DEVICE=${DEVICE}
ENTRYPOINT ["python", "/app/src/predict.py"]
