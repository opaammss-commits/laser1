# ADR-008: Persistent Machine and Material Profiles

**Status:** Proposed implementation baseline  
**Scope:** Local SQLite persistence for reusable machine and material presets.

## Decision

Machine and material presets are first-class local records stored in the existing SQLite database under the user DataRoot. They are not stored in LocalStorage and are not written into the installation directory. The profile store is accessed only by the Rust/Tauri repository boundary; the Python engineering sidecar receives an explicit profile snapshot per calculation and never opens SQLite.

## Profile categories

- `machine`: controller-independent machine geometry and motion/calibration settings, including work area, feed and rapid speeds, acceleration, pierce/start delays, and calibration factors.
- `material`: material identity and thickness plus operation-specific speed, power, and pass-count settings. Power is retained as a process setting, not treated as a time-estimation input unless a future validated model requires it.

## Persistence rules

- Use stable profile IDs; names are editable and are not identifiers.
- Keep machine and material records in separate logical categories.
- Permit at most one default profile per category. Changing the default is transactional.
- Validate category, ID, name, and payload shape at the Rust boundary; never trust frontend-only validation.
- Store numeric engineering quantities in explicit units in the payload (for example `work_area_width_mm`, `cut_speed_mm_s`, `pierce_delay_ms`). Do not use ambiguous unitless field names.
- Use SQLite schema migrations. Never delete or recreate a database on migration failure.
- Profile deletion must not cascade into historical jobs; jobs will eventually snapshot the selected profile values.

## Compatibility and safety

The sidecar remains brand/controller independent and receives immutable calculation inputs. No automatic DXF nesting is introduced. Defaults must be explicit and user-editable; this ADR does not assert calibrated accuracy for any particular Ruida/RDWorks machine.

## Acceptance criteria

- Create, list, update, set-default, and delete machine/material profiles through Rust repository APIs.
- Enforce one default per category inside a transaction and reject malformed payloads.
- Reopen the database and verify profile persistence.
- Verify migration from the current schema without losing bootstrap settings.
- Add Tauri commands and a Persian UI for managing profiles.
- Run Linux and Windows CI; then verify the UI on a real Windows build.
