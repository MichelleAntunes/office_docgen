# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
# The FRP client block follows Nextcloud's context_agent Dockerfile (HaRP support).

FROM python:3.13-slim-trixie AS builder

RUN apt-get update && \
  apt-get install -y --no-install-recommends curl && \
  rm -rf /var/lib/apt/lists/*

ARG FRP_VERSION=0.71.0
RUN set -ex; \
    case "$(uname -m)" in \
      aarch64) FRP_ARCH="arm64" ;; \
      *) FRP_ARCH="amd64" ;; \
    esac; \
    FRP_TGZ="frp_${FRP_VERSION}_linux_${FRP_ARCH}.tar.gz"; \
    FRP_BASE="https://github.com/fatedier/frp/releases/download/v${FRP_VERSION}"; \
    curl -fsSL "$FRP_BASE/$FRP_TGZ" -o "/tmp/$FRP_TGZ"; \
    curl -fsSL "$FRP_BASE/frp_sha256_checksums.txt" -o /tmp/frp_sha256_checksums.txt; \
    awk -v f="$FRP_TGZ" '$2 == f' /tmp/frp_sha256_checksums.txt > /tmp/frp.checksum; \
    test -s /tmp/frp.checksum; \
    (cd /tmp && sha256sum -c frp.checksum); \
    tar -C /tmp -xzf "/tmp/$FRP_TGZ"; \
    cp "/tmp/frp_${FRP_VERSION}_linux_${FRP_ARCH}/frpc" /usr/local/bin/frpc; \
    chmod +x /usr/local/bin/frpc

WORKDIR /opt/app
COPY requirements.txt ./
RUN python -m venv .venv && .venv/bin/pip install --no-cache-dir -r requirements.txt

FROM python:3.13-slim-trixie

# procps provides pgrep, required by healthcheck.sh.
# libreoffice-writer/calc-nogui + fonts: headless .docx -> .pdf and .xlsx -> .ods conversion.
RUN apt-get update && \
  apt-get install -y --no-install-recommends procps libreoffice-writer-nogui libreoffice-calc-nogui fonts-liberation fonts-dejavu-core && \
  rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/bin/frpc /usr/local/bin/frpc
COPY --from=builder /opt/app/.venv /opt/app/.venv
COPY ex_app /ex_app

COPY --chmod=775 healthcheck.sh /
COPY --chmod=775 start.sh /

WORKDIR /ex_app/lib
ENV PYTHONPATH="/"
ENTRYPOINT ["/start.sh", "/opt/app/.venv/bin/python", "main.py"]
HEALTHCHECK --interval=2s --timeout=2s --retries=300 CMD /healthcheck.sh
