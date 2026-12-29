import assert from 'node:assert/strict';
import { mapMachineProfilePayload, mapMaterialProfilePayload } from '../../src/lib/dxfProfiles.ts';
assert.deepEqual(mapMachineProfilePayload({
  acceleration_mm_per_s2: 1200, path_start_overhead_seconds: 0.25, calibration_factor: 1.1,
  operation_calibration_factors: { cut: 1.2, vector_engrave: 0.95, score: 0, invalid: '1.4', nan: Number.NaN },
}), {
  acceleration: '1200', pathStartOverhead: '0.25', calibrationFactor: '1.1',
  operationCalibration: { cut: '1.2', vector_engrave: '0.95' },
});
assert.deepEqual(mapMachineProfilePayload({}), {
  acceleration: '', pathStartOverhead: '0', calibrationFactor: '1', operationCalibration: {},
});
assert.deepEqual(mapMaterialProfilePayload({
  operation_speeds_mm_s: { cut: 22.5, vector_engrave: 300, score: -1, invalid: '20' },
  pass_counts: { cut: 2, vector_engrave: 1, score: 0, invalid: 1.5 },
  pierce_delay_seconds: { cut: 0.3, vector_engrave: 0, score: -1, invalid: '0.1' },
}), {
  vectorSpeeds: { cut: '22.5', vector_engrave: '300' },
  passCounts: { cut: '2', vector_engrave: '1' },
  pierceDelays: { cut: '0.3', vector_engrave: '0' },
});
assert.deepEqual(mapMaterialProfilePayload({}), { vectorSpeeds: {}, passCounts: {}, pierceDelays: {} });
console.log('DXF profile mapping tests passed: all assertions succeeded.');
