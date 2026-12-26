# Toolchains & Check Detection

Always prefer the project's own scripts (`Makefile`, `package.json` scripts,
`pyproject.toml` tool configs, or `.github/workflows/`) over generic defaults.
Run `python scripts/detect_checks.py` to inspect detected marker files and
suggested commands for a repository.

## Marker-to-Command Map

| Marker | Build | Test | Lint | Types |
|---|---|---|---|---|
| `package.json` | `npm run build` | `npm test` | `eslint .` | `tsc --noEmit` |
| `pyproject.toml` | — | `pytest` | `ruff check .` | `mypy .` |
| `go.mod` | `go build ./...` | `go test ./...` | `go vet ./...` | — |
| `Cargo.toml` | `cargo build` | `cargo test` | `cargo clippy` | — |
| `pom.xml` | `mvn -q package` | `mvn test` | `mvn checkstyle:check` | — |
| `build.gradle` / `.kts` | `./gradlew build` | `./gradlew test` | `./gradlew check` | — |
