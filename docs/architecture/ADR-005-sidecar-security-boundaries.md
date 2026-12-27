# ADR-005: Python Sidecar Security Boundaries & Threat Model

- **Status:** Approved — Honest Boundary Statement

## Classification

The Python engineering sidecar (`lasercalc_engine`) is classified as an **application-isolated local compute worker** — **NOT** an OS-level sandboxed container.

## Enforced Controls (Phase 0 / MVP)

1. **Zero Listening Network Ports:** Rust ↔ Python communicates solely via anonymous OS `stdin`/`stdout` pipes using 4-byte big-endian length-prefixed UTF-8 JSON-RPC 2.0 frames. No TCP/HTTP server is opened.
2. **Diagnostic Log Separation:** Python logs strictly to `stderr`; `stdout` carries exclusively framed JSON-RPC messages.
3. **No Database Access:** Python receives no SQLite file path, no credentials, and no financial pricing tables. Rust is the sole database writer and financial engine.
4. **Windows Process Lifecycle Binding:** On Windows, Rust places the Python sidecar inside a **Windows Job Object** with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` so closing or crashing LaserCalc terminates the worker cleanly.
5. **Least-Privilege Tauri v2 Capabilities:** WebView2 has no arbitrary shell execution, no unrestricted `fs` access, and a strict CSP blocking remote scripts/resources.
6. **Parser Hardening (Phase 1 scope):** `defusedxml` for SVG, magic-byte & decompression-bomb caps for images, finite-coordinate/entity caps and disabled XREFs for DXF.

## Explicitly NOT Enforced at OS Level by Default

When spawned as a normal child process on Windows, the Python sidecar **inherits the current user's Windows security token**:

- **OS-level outbound network blocking is NOT enforced** by default.
- **OS-level filesystem isolation is NOT enforced** by default (a hypothetical native C/C++ exploit in an underlying library could access files the logged-in Windows user can access).

## Future Hardening Option

Post-MVP security milestones may evaluate Windows **AppContainer / Restricted Token** + explicit ACLs on `<DataRoot>\cache\` + Job Object memory limits. OS-level isolation will only be claimed after automated Windows tests prove unauthorized filesystem and network calls are blocked.
