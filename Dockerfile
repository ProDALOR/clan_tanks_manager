# syntax=docker/dockerfile:1
FROM node:22-alpine AS ui
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ frontend/
COPY web/index.html web/style.css web/hero.png web/
RUN npm run build

FROM rust:1.96-alpine AS server
RUN apk add --no-cache build-base
WORKDIR /build
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && touch src/main.rs && cargo fetch --locked
COPY src/ src/
ENV RUSTFLAGS="-C target-feature=+crt-static"
RUN cargo build --locked --release && mkdir -p /state/data

FROM scratch
COPY --from=server --chown=10001:10001 /state/ /
COPY --from=server /build/target/release/clan-cards /app/clan-cards
COPY --from=ui /build/web/ /app/web/
WORKDIR /app
USER 10001:10001
ENV CLAN_BIND=0.0.0.0 CLAN_PORT=8787 CLAN_DB=/data/hangars.sqlite3 TANKI_DIR=/game CLAN_CONFIG=/run/config/clan_cards.json
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 CMD ["/app/clan-cards", "--healthcheck"]
ENTRYPOINT ["/app/clan-cards"]
