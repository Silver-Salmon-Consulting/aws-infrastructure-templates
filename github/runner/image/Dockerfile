# Ephemeral GitHub Actions runner image for the Fargate runner stack.
#
#   docker buildx build --platform linux/amd64 -t <ecr-repo-uri>:latest --push .
#   docker buildx build --platform linux/arm64 -t <ecr-repo-uri>:latest --push .   # CpuArchitecture=ARM64
#
# The image architecture must match the stack's CpuArchitecture parameter.
# Add --target playwright for the image with Chromium.
FROM node:24-bookworm-slim AS node

FROM ubuntu:24.04 AS base

ARG TARGETARCH
# Leave empty to install the latest runner release at build time.
ARG RUNNER_VERSION=""

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl git jq sudo unzip zip tar gzip libicu74 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd -m -s /bin/bash runner \
 && echo "runner ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/runner

# Tools that GitHub-hosted runners preinstall and deploy workflows commonly call:
# AWS CLI v2 and the GitHub CLI.
RUN set -eux; \
    case "${TARGETARCH}" in amd64) aws_arch=x86_64 ;; arm64) aws_arch=aarch64 ;; *) echo "unsupported arch ${TARGETARCH}" >&2; exit 1 ;; esac; \
    curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-${aws_arch}.zip" -o /tmp/awscli.zip; \
    unzip -q /tmp/awscli.zip -d /tmp; \
    /tmp/aws/install; \
    rm -rf /tmp/aws /tmp/awscli.zip; \
    curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg -o /usr/share/keyrings/githubcli-archive-keyring.gpg; \
    echo "deb [arch=${TARGETARCH} signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" > /etc/apt/sources.list.d/github-cli.list; \
    apt-get update; \
    apt-get install -y --no-install-recommends gh; \
    rm -rf /var/lib/apt/lists/*; \
    aws --version; gh --version

USER runner
WORKDIR /home/runner/actions-runner

RUN set -eux; \
    case "${TARGETARCH}" in amd64) arch=x64 ;; arm64) arch=arm64 ;; *) echo "unsupported arch ${TARGETARCH}" >&2; exit 1 ;; esac; \
    version="${RUNNER_VERSION:-$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest | jq -r .tag_name | sed 's/^v//')}"; \
    curl -fsSL "https://github.com/actions/runner/releases/download/v${version}/actions-runner-linux-${arch}-${version}.tar.gz" | tar xz; \
    sudo ./bin/installdependencies.sh

COPY --chown=runner:runner entrypoint.sh /home/runner/entrypoint.sh
RUN chmod +x /home/runner/entrypoint.sh

ENTRYPOINT ["/home/runner/entrypoint.sh"]

# Adds Node.js and Playwright's Chromium, for browser tests. Jobs here cannot use
# "container:", so this takes the place of mcr.microsoft.com/playwright. Keep
# PLAYWRIGHT_VERSION equal to the @playwright/test version the tests use.
FROM base AS playwright
ARG PLAYWRIGHT_VERSION=1.65.2
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
USER root
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN set -eux; \
    ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm; \
    ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx; \
    cd /tmp; \
    npx -y "playwright@${PLAYWRIGHT_VERSION}" install --with-deps chromium; \
    chown -R runner:runner "$PLAYWRIGHT_BROWSERS_PATH"; \
    rm -rf /root/.npm /var/lib/apt/lists/*
USER runner

# The plain runner stays the image built when no --target is given.
FROM base
