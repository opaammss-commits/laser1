/**
 * DXF screen adapter for the imported laser2 layout.
 *
 * The old screen rendered fabricated sample geometry after file selection.
 * Reuse laser1's established, backend-connected DXF workflow instead. Keep the
 * legacy props temporarily so the isolated laser2 shell remains type-compatible;
 * its mock inventory/order callbacks are intentionally not invoked here.
 */
import { DxfAnalysisView } from '../../../components/DxfAnalysisView';

export function DxfCalculatorView() {
  return <DxfAnalysisView />;
}
