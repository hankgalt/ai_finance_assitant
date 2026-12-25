FROM python:3.12.16-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS builder

ARG UV_VERSION=0.13.4

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    FASTEMBED_CACHE_PATH=/opt/fastembed-cache \
    PATH="/app/.venv/bin:${PATH}"

WORKDIR /app

RUN python -m pip install --no-cache-dir "uv==${UV_VERSION}"

COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/src ./src
RUN uv sync --frozen --no-dev --no-editable \
    && python -c "from ai_finance_assistant.knowledge.representations import FastEmbedEncoder; encoder = FastEmbedEncoder(); encoder.embed_dense(['cache warmup']); encoder.embed_sparse(['cache warmup'])"

FROM python:3.12.16-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS runtime

ARG VCS_REF=unknown

LABEL org.opencontainers.image.source="https://github.com/hankgalt/ai_finance_assitant" \
      org.opencontainers.image.revision="${VCS_REF}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/opt/fastembed-cache \
    PATH="/app/.venv/bin:${PATH}" \
    HF_HUB_OFFLINE=1

WORKDIR /app

RUN apt-get update \
    && apt-get install --yes --no-install-recommends --only-upgrade \
        bsdutils=1:2.38.1-5+deb12u4 \
        libblkid1=2.38.1-5+deb12u4 \
        libc-bin=2.36-9+deb12u15 \
        libc6=2.36-9+deb12u15 \
        libmount1=2.38.1-5+deb12u4 \
        libpam-modules=1.5.2-6+deb12u3 \
        libpam-modules-bin=1.5.2-6+deb12u3 \
        libpam-runtime=1.5.2-6+deb12u3 \
        libpam0g=1.5.2-6+deb12u3 \
        libsmartcols1=2.38.1-5+deb12u4 \
        libuuid1=2.38.1-5+deb12u4 \
        libzstd1=1.5.4+dfsg2-5+deb12u1 \
        login=1:4.13.1+dfsg1-0+deb12u1 \
        mount=2.38.1-5+deb12u4 \
        passwd=1:4.13.1+dfsg1-0+deb12u1 \
        util-linux=2.38.1-5+deb12u4 \
        util-linux-extra=2.38.1-5+deb12u4 \
        zlib1g=1:1.2.13.dfsg-1+deb12u1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 aifa \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin aifa

COPY --from=builder --chown=10001:10001 /app /app
COPY --from=builder --chown=10001:10001 /opt/fastembed-cache /opt/fastembed-cache

USER 10001:10001
EXPOSE 8080

CMD ["uvicorn", "ai_finance_assistant.api.app:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--no-access-log"]

