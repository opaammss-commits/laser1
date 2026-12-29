export interface MachineProfileFormValues {
  acceleration: string;
  pathStartOverhead: string;
  calibrationFactor: string;
  operationCalibration: Record<string, string>;
}
export interface MaterialProfileFormValues {
  vectorSpeeds: Record<string, string>;
  passCounts: Record<string, string>;
  pierceDelays: Record<string, string>;
}
function asRecord(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : {};
}
function positiveNumberMap(value: unknown): Record<string, string> {
  return Object.fromEntries(Object.entries(asRecord(value))
    .filter(([, item]) => typeof item === 'number' && Number.isFinite(item) && item > 0)
    .map(([key, item]) => [key, String(item)]));
}
export function mapMachineProfilePayload(payload: Record<string, unknown>): MachineProfileFormValues {
  return {
    acceleration: typeof payload.acceleration_mm_per_s2 === 'number' && Number.isFinite(payload.acceleration_mm_per_s2) && payload.acceleration_mm_per_s2 > 0 ? String(payload.acceleration_mm_per_s2) : '',
    pathStartOverhead: typeof payload.path_start_overhead_seconds === 'number' && Number.isFinite(payload.path_start_overhead_seconds) && payload.path_start_overhead_seconds >= 0 ? String(payload.path_start_overhead_seconds) : '0',
    calibrationFactor: typeof payload.calibration_factor === 'number' && Number.isFinite(payload.calibration_factor) && payload.calibration_factor > 0 ? String(payload.calibration_factor) : '1',
    operationCalibration: positiveNumberMap(payload.operation_calibration_factors),
  };
}
export function mapMaterialProfilePayload(payload: Record<string, unknown>): MaterialProfileFormValues {
  const passes = asRecord(payload.pass_counts);
  const delays = asRecord(payload.pierce_delay_seconds);
  return {
    vectorSpeeds: positiveNumberMap(payload.operation_speeds_mm_s),
    passCounts: Object.fromEntries(Object.entries(passes)
      .filter(([, value]) => Number.isInteger(value) && Number(value) > 0)
      .map(([key, value]) => [key, String(value)])),
    pierceDelays: Object.fromEntries(Object.entries(delays)
      .filter(([, value]) => typeof value === 'number' && Number.isFinite(value) && value >= 0)
      .map(([key, value]) => [key, String(value)])),
  };
}
