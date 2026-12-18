ARG IMAGE_REGISTRY=docker.io/library
FROM ${IMAGE_REGISTRY}/haxe:4.3.7@sha256:bba68cba459a4ae28eb3cdf750d6a3af6236e3aaa2c8d66e8c2e5bb3e26c0bb0 AS panel
WORKDIR /build
COPY client/scaleform/ client/scaleform/
RUN mkdir dist && haxe client/scaleform/build.hxml

FROM ${IMAGE_REGISTRY}/python:2.7.18-slim-buster@sha256:6c1ffdff499e29ea663e6e67c9b6b9a3b401d554d2c9f061f9a45344e3992363 AS mod
WORKDIR /build
COPY Cargo.toml ./
COPY scripts/build.py scripts/
COPY client/mod_clan_cards.py client/ctm_roster.py client/ctm_models.py client/
COPY --from=panel /build/dist/ctm-roster.swf /build/dist/ctm-launcher.swf dist/
COPY client/tooltip/ client/tooltip/
RUN python scripts/build.py

FROM ${IMAGE_REGISTRY}/node:22-alpine AS ui
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY Update-ClanCards.ps1 ./
COPY frontend/ frontend/
COPY web/index.html web/style.css web/hero.png web/
RUN npm run build

FROM ${IMAGE_REGISTRY}/rust:1.96-alpine AS server
RUN apk add --no-cache build-base
WORKDIR /build
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && touch src/main.rs && cargo fetch --locked
COPY src/ src/
COPY config/events/ config/events/
# Only the runtime binary needs static linkage. Host proc macros load dynamically.
RUN target="$(rustc -vV | sed -n 's/^host: //p')" && \
    RUSTFLAGS="-C target-feature=+crt-static" cargo build --locked --release --target "$target" && \
    cp "target/$target/release/clan-cards" /clan-cards && mkdir -p /state/data

FROM scratch
COPY --from=server --chown=10001:10001 /state/ /
COPY --from=server /clan-cards /app/clan-cards
COPY --from=ui /build/web/ /app/web/
COPY --from=mod /build/dist/ /app/dist/
WORKDIR /app
COPY config/events/ config/events/
USER 10001:10001
ENV CLAN_BIND=0.0.0.0 CLAN_PORT=8787 CLAN_DB=/data/hangars.sqlite3 CLAN_CONFIG=/run/config/clan_cards.json
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 CMD ["/app/clan-cards", "--healthcheck"]
ENTRYPOINT ["/app/clan-cards"]
