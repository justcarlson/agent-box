# Deterministic local gate: the same checks CI runs in its `check` job.
check:
    cargo fmt --check
    cargo clippy --locked --all-targets -- -D warnings
    cargo test --locked
