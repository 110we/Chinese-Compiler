FROM rust:1.83-bookworm AS build
WORKDIR /src
COPY runtime/rust-vm/Cargo.toml runtime/rust-vm/Cargo.toml
COPY runtime/rust-vm/src runtime/rust-vm/src
RUN cargo build --release --manifest-path runtime/rust-vm/Cargo.toml

FROM debian:bookworm-slim
COPY --from=build /src/runtime/rust-vm/target/release/zhong-vm /usr/local/bin/zhong-vm
RUN mkdir -p /input && chown 65532:65532 /input
USER 65532:65532
ENTRYPOINT ["/usr/local/bin/zhong-vm"]
