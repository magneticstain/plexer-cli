# syntax=docker/dockerfile:1

# ARCH: arm64/v8

FROM ghcr.io/astral-sh/uv:python3.15-alpine3.23@sha256:a7a1fcd9416c5fcccde50350d413b812f8685859cb1ecd89f49e127c190cae53  AS build

WORKDIR /build

COPY pyproject.toml uv.lock README.md LICENSE /build/
RUN mkdir -p /build/src
COPY src/ /build/src/

RUN uv sync --group build

RUN apk update && \
    apk add --no-cache libmagic pipx

# https://pipx.pypa.io/latest/how-to/pin-packages.html
RUN pipx install hatch==1.33.0 && pipx pin hatch
RUN PATH="$PATH:/root/.local/bin" hatch build

########################

FROM python:3.15-alpine3.23@sha256:32f06114a111c2467804d06194c5584f16804a78cfaf427fb1fcbb0b3391d0f1

RUN addgroup --system --gid 1001 plexer && \
    adduser --system --uid 1001 --ingroup plexer plexer

COPY --chown=plexer:plexer --from=build /build/dist/ /app/dist/

RUN python -m venv /app/venv
ENV PATH="/app/venv/bin:$PATH"
RUN pip install /app/dist/plexer_cli-*.whl

USER plexer

ENTRYPOINT [ "/app/venv/bin/plexer" ]
CMD [ "--help" ]
