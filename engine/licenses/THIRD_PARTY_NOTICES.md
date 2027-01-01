# Third-party notices — LaserCalc V6

This distribution bundles the upstream Sparrow optimizer as a separate executable.

## Sparrow 0.3.0
- Project: https://github.com/JeroenGar/sparrow
- Pinned source tag: `v0.3.0`
- License: MIT
- License text: `Sparrow-MIT.txt`

## jagua-rs 1.0.0
- Project: https://github.com/JeroenGar/jagua-rs
- Pinned source tag: `v1.0.0`
- License: Mozilla Public License 2.0 (MPL-2.0)
- License text: `Jagua-rs-MPL-2.0.txt`
- Corresponding source code: `jagua-rs-v1.0.0-source.zip`

The bundled Sparrow executable is built from the pinned Sparrow release and links to jagua-rs 1.0.0. The corresponding jagua-rs source archive and MPL-2.0 license are distributed in the installer's `licenses` directory so recipients can obtain the MPL-covered source form.

The installer also contains `RUST_DEPENDENCIES.json`, a machine-readable inventory of the resolved Rust packages and their declared license expressions, plus `rust-vendor-source.zip`, which includes the vendored source trees and their upstream license/copyright files. Review this inventory before any public/commercial distribution; do not strip the vendor archive from the installer.
