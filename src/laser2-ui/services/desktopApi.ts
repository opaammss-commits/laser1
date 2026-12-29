/**
 * Typed boundary between the imported laser2 presentation and the real Tauri backend.
 *
 * Keep this module free of mock data and UI state. Only commands that already exist
 * in apps/desktop/src-tauri/src/commands/mod.rs are exposed here.
 */
export type ProfileCategory = 'machine' | 'material';

export interface PersistentProfile {
  id: string;
  category: ProfileCategory;
  name: string;
  payload: Record<string, unknown>;
  isDefault: boolean;
}

export interface DxfAnalyzeOptions {
  filePath: string;
  unitOverrideCode?: number;
  layerMapping?: Record<string, string>;
  vectorMachineProfile?: Record<string, unknown>;
}

export interface RasterEstimateInput {
  job: Record<string, unknown>;
  profile: Record<string, unknown>;
}

export interface WholeTomanRoundingResult {
  raw_rial_i64: number;
  rounded_toman_i64: number;
  rounded_rial_i64: number;
  rounding_adjustment_rial_i64: number;
}

function getInvoke() {
  const invoke = window.__TAURI__?.core?.invoke;
  if (!invoke) {
    throw new Error('ارتباط با هسته دسکتاپ برقرار نیست. برنامه را در نسخه دسکتاپ اجرا کنید.');
  }
  return invoke.bind(window.__TAURI__!.core);
}

/** Keep generic result typing separate from the overloaded Tauri global declaration. */
function invokeCommand<T>(
  command: string,
  args?: Record<string, unknown>,
): Promise<T> {
  return getInvoke()(command, args) as Promise<T>;
}

/** Select a real DXF file through the native desktop dialog. */
export async function pickDxfFile(): Promise<string | null> {
  return invokeCommand<string | null>('pick_dxf_file');
}

/** Analyze the selected DXF using the existing Python sidecar engine. */
export async function analyzeDxf<TReport = Record<string, unknown>>(
  options: DxfAnalyzeOptions,
): Promise<TReport> {
  if (!options.filePath.trim()) throw new Error('مسیر فایل DXF خالی است.');
  return invokeCommand<TReport>('analyze_dxf', {
    filePath: options.filePath,
    ...(options.unitOverrideCode === undefined
      ? {}
      : { unitOverrideCode: options.unitOverrideCode }),
    ...(options.layerMapping === undefined ? {} : { layerMapping: options.layerMapping }),
    ...(options.vectorMachineProfile === undefined
      ? {}
      : { vectorMachineProfile: options.vectorMachineProfile }),
  });
}

/** Estimate raster engraving time through the existing sidecar command. */
export async function estimateRasterTime<TEstimate = Record<string, unknown>>(
  input: RasterEstimateInput,
): Promise<TEstimate> {
  return invokeCommand<TEstimate>('estimate_raster_time', {
    job: input.job,
    profile: input.profile,
  });
}

export async function listProfiles(category: ProfileCategory): Promise<PersistentProfile[]> {
  return invokeCommand<PersistentProfile[]>('list_profiles', { category });
}

export async function saveProfile(profile: PersistentProfile): Promise<void> {
  return invokeCommand<void>('save_profile', { profile });
}

export async function deleteProfile(category: ProfileCategory, id: string): Promise<void> {
  return invokeCommand<void>('delete_profile', { category, id });
}

export async function convertRialToToman(
  rialStr: string,
): Promise<WholeTomanRoundingResult> {
  return invokeCommand<WholeTomanRoundingResult>('convert_rial_to_toman', { rialStr });
}

export async function pingSidecar<T = Record<string, unknown>>(): Promise<T> {
  return invokeCommand<T>('ping_sidecar');
}
