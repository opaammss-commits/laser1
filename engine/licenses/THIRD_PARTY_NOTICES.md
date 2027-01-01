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

The bundled Sparrow executable is built from the pinned Sparrow release and links to jagua-rs 1.0.0. The corresponding jagua-rs source archive and MPL-2.0 license are distributed in the installer's `licenses` directory. The upstream source archive is provided so recipients of the executable can obtain the MPL-covered source form.

Other transitive Rust dependencies retain their respective upstream license and copyright notices. The release pipeline must generate and review a complete dependency license inventory before public distribution; this notice is not a substitute for that inventory.
