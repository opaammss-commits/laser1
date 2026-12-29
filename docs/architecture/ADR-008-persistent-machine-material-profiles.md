# ADR-008: Persistent Machine and Material Profiles

**Status:** Accepted  
**Scope:** Local SQLite persistence for reusable machine and material presets.

## Decision

Machine and material presets are first-class local records stored in the existing SQLite database under the user DataRoot. They are not stored in LocalStorage and are not written into the installation directory. The profile store is accessed only by the Rust/Tauri repository boundary; the Python engineering sidecar receives an explicit profile snapshot per calculation and never opens SQLite.

## Profile categories

- `machine`: controller-independent machine geometry and motion/calibration settings. The DXF vector estimator currently consumes `acceleration_mm_per_s2`, `path_start_overhead_seconds`, `calibration_factor`, and `operation_calibration_factors`.
- `material`: material identity and thickness plus operation-specific `operation_speeds_mm_s`, `pass_counts`, and `pierce_delay_seconds`. Power is retained as a process setting, not treated as a time-estimation input unless a future validated model requires it.

## Persistence rules

- Use stable profile IDs; names are editable and are not identifiers.
- Keep machine and material records in separate logical categories.
- Permit at most one default profile per category. Changing the default is transactional.
- Validate category, ID, name, and payload shape at the Rust boundary; never trust frontend-only validation.
- Store numeric engineering quantities in explicit units in the payload. The current vector-estimation profile contract is listed below; operation keys are `cut`, `vector_engrave`, and `score`.

## DXF vector-estimation payload contract

Machine profile example:

```json
{
  "acceleration_mm_per_s2": 1000,
  "path_start_overhead_seconds": 0.05,
  "calibration_factor": 1.0,
  "operation_calibration_factors": {
    "cut": 1.0,
    "vector_engrave": 1.0,
    "score": 1.0
  }
}
```

Material profile example:

```json
{
  "thickness_mm": 3,
  "operation_speeds_mm_s": {
    "cut": 22,
    "vector_engrave": 300,
    "score": 30
  },
  "pass_counts": {
    "cut": 1,
    "vector_engrave": 1,
    "score": 1
  },
  "pierce_delay_seconds": {
    "cut": 0,
    "vector_engrave": 0,
    "score": 0
  },
  "power_percent": {
    "cut": 52,
    "vector_engrave": 15,
    "score": 10
  }
}
```

The UI converts material speeds from mm/s to mm/min at the sidecar boundary. Invalid or missing optional payload values are not applied; required estimator inputs remain subject to the estimator's existing validation. Power, thickness, and work-area metadata do not alter the current time model. Switching profiles replaces the corresponding profile-controlled form values (rather than retaining stale values from the previously selected profile); users can then make per-job manual overrides.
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
