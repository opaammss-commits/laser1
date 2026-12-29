import { DxfEnginePanel } from './DxfEnginePanel';

/**
 * Laser2-native DXF workspace.
 *
 * Keep the final laser2 visual shell while delegating file selection and analysis
 * to the existing Tauri/Python DXF engine through DxfEnginePanel.
 */
export function DxfCalculatorView() {
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900 dark:text-[#edf0f5]">
          محاسبه و نمایش DXF
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-[#8b96aa]">
          واردکردن فایل، تحلیل مسیرهای برش و حکاکی و برآورد زمان و هزینه؛ بدون تغییر فایل اصلی و بدون چیدمان خودکار.
        </p>
      </div>
      <DxfEnginePanel />
    </div>
  );
}
