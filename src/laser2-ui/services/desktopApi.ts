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

declare global {
  interface Window {
    __LASERCALC_E2E__?: { consumeDxfPath?: () => string | null };
  }
}

/** Select a real DXF file through the native desktop dialog. */
export async function pickDxfFile(): Promise<string | null> {
  // The hook is compiled out of production builds and keeps WebView2 E2E
  // independent from native file-dialog automation.
  const testPath = import.meta.env.DEV
    ? window.__LASERCALC_E2E__?.consumeDxfPath?.()
    : null;
  if (testPath) return testPath;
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


export interface DesktopCustomer {
  id: string;
  full_name: string;
  phone: string | null;
  email: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface DesktopOrderItemMaterial {
  material_id: string;
  material_name: string;
  stock_unit: string;
  quantity_milli: number;
  unit_cost_rial: number;
}

export interface DesktopOrderItem {
  id: string;
  description: string;
  quantity_milli: number;
  unit_price_rial: number;
  line_total_rial: number;
  material_cost_rial: number;
  materials: DesktopOrderItemMaterial[];
}

export interface DesktopMaterial {
  id: string;
  name: string;
  material_type: string;
  thickness_microns: number | null;
  stock_unit: string;
  reorder_level_milli: number;
  default_unit_cost_rial: number;
  stock_quantity_milli: number;
  created_at: string;
  updated_at: string;
}

export interface DesktopOrder {
  id: string;
  order_number: string;
  customer_id: string | null;
  customer_name: string | null;
  status: 'draft' | 'confirmed' | 'in_progress' | 'completed' | 'cancelled';
  subtotal_rial: number;
  discount_rial: number;
  tax_rial: number;
  total_rial: number;
  paid_rial: number;
  balance_rial: number;
  notes: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  items: DesktopOrderItem[];
}

export interface CreateDesktopOrderInput {
  customerId: string | null;
  description: string;
  totalToman: number;
  notes?: string;
  materials?: Array<{ materialId: string; quantityMilli: number }>;
}

export interface RecordDesktopPaymentInput {
  orderId: string;
  amountToman: number;
  note?: string;
  paymentMethod?: 'cash' | 'card' | 'transfer' | 'other';
  paidAt?: string;
}

export async function listCustomers(search?: string): Promise<DesktopCustomer[]> {
  return invokeCommand<DesktopCustomer[]>('list_customers', { search: search?.trim() || null });
}

export interface SaveDesktopCustomerInput {
  id?: string;
  fullName: string;
  phone?: string;
  email?: string;
  notes?: string;
}

export async function createCustomer(input: SaveDesktopCustomerInput): Promise<DesktopCustomer> {
  const fullName = input.fullName.trim();
  if (!fullName) throw new Error('نام مشتری الزامی است.');
  return invokeCommand<DesktopCustomer>('create_customer', { customer: {
    full_name: fullName,
    phone: input.phone?.trim() || null,
    email: input.email?.trim() || null,
    notes: input.notes?.trim() || null,
  }});
}

export async function updateCustomer(input: SaveDesktopCustomerInput & { id: string }): Promise<DesktopCustomer> {
  const fullName = input.fullName.trim();
  if (!input.id.trim() || !fullName) throw new Error('شناسه و نام مشتری الزامی است.');
  return invokeCommand<DesktopCustomer>('update_customer', { customer: {
    id: input.id,
    full_name: fullName,
    phone: input.phone?.trim() || null,
    email: input.email?.trim() || null,
    notes: input.notes?.trim() || null,
  }});
}

export async function archiveCustomer(id: string): Promise<void> {
  if (!id.trim()) throw new Error('شناسه مشتری نامعتبر است.');
  return invokeCommand<void>('archive_customer', { id });
}

export async function listMaterials(search?: string): Promise<DesktopMaterial[]> {
  return invokeCommand<DesktopMaterial[]>('list_materials', { search: search?.trim() || null });
}

export async function listOrders(search?: string): Promise<DesktopOrder[]> {
  return invokeCommand<DesktopOrder[]>('list_orders', { search: search?.trim() || null });
}

export async function createOrder(input: CreateDesktopOrderInput): Promise<DesktopOrder> {
  const description = input.description.trim();
  if (!description) throw new Error('شرح سفارش الزامی است.');
  if (!Number.isSafeInteger(input.totalToman) || input.totalToman < 0) {
    throw new Error('مبلغ سفارش باید عدد صحیح و معتبر باشد.');
  }
  const unitPriceRial = input.totalToman * 10;
  if (!Number.isSafeInteger(unitPriceRial)) throw new Error('مبلغ سفارش از محدوده مجاز بیشتر است.');
  return invokeCommand<DesktopOrder>('create_order', {
    order: {
      customer_id: input.customerId || null,
      items: [{
        description,
        quantity_milli: 1000,
        unit_price_rial: unitPriceRial,
        materials: (input.materials ?? []).map((material) => ({
          material_id: material.materialId,
          quantity_milli: material.quantityMilli,
        })),
      }],
      discount_rial: 0,
      tax_rial: 0,
      notes: input.notes?.trim() || null,
    },
  });
}

export async function updateOrder(input: CreateDesktopOrderInput & { id: string }): Promise<DesktopOrder> {
  const description = input.description.trim();
  if (!input.id.trim() || !description) throw new Error('شناسه و شرح سفارش الزامی است.');
  if (!Number.isSafeInteger(input.totalToman) || input.totalToman < 0) {
    throw new Error('مبلغ سفارش باید عدد صحیح و معتبر باشد.');
  }
  const unitPriceRial = input.totalToman * 10;
  if (!Number.isSafeInteger(unitPriceRial)) throw new Error('مبلغ سفارش از محدوده مجاز بیشتر است.');
  return invokeCommand<DesktopOrder>('update_order', {
    order: {
      id: input.id,
      customer_id: input.customerId || null,
      items: [{
        description,
        quantity_milli: 1000,
        unit_price_rial: unitPriceRial,
        materials: (input.materials ?? []).map((material) => ({
          material_id: material.materialId,
          quantity_milli: material.quantityMilli,
        })),
      }],
      discount_rial: 0,
      tax_rial: 0,
      notes: input.notes?.trim() || null,
    },
  });
}

export async function updateOrderStatus(
  id: string,
  status: DesktopOrder['status'],
): Promise<DesktopOrder> {
  return invokeCommand<DesktopOrder>('update_order_status', { id, status });
}

export async function recordOrderPayment(input: RecordDesktopPaymentInput): Promise<DesktopOrder> {
  if (!Number.isSafeInteger(input.amountToman) || input.amountToman <= 0) {
    throw new Error('مبلغ پرداخت باید عدد صحیح و بیشتر از صفر باشد.');
  }
  const amountRial = input.amountToman * 10;
  if (!Number.isSafeInteger(amountRial)) throw new Error('مبلغ پرداخت از محدوده مجاز بیشتر است.');
  return invokeCommand<DesktopOrder>('record_order_payment', {
    payment: {
      order_id: input.orderId,
      amount_rial: amountRial,
      payment_method: input.paymentMethod ?? 'cash',
      reference: null,
      note: input.note?.trim() || null,
      paid_at: input.paidAt ?? null,
    },
  });
}

export interface RecordDesktopRefundInput {
  orderId: string;
  amountToman: number;
  note?: string;
  paymentMethod?: 'cash' | 'card' | 'transfer' | 'other';
  paidAt?: string;
}

export async function recordOrderRefund(input: RecordDesktopRefundInput): Promise<DesktopOrder> {
  if (!input.orderId.trim()) throw new Error('شناسه سفارش نامعتبر است.');
  if (!Number.isSafeInteger(input.amountToman) || input.amountToman <= 0) {
    throw new Error('مبلغ بازپرداخت باید عدد صحیح و بیشتر از صفر باشد.');
  }
  const amountRial = input.amountToman * 10;
  if (!Number.isSafeInteger(amountRial)) throw new Error('مبلغ بازپرداخت از محدوده مجاز بیشتر است.');
  return invokeCommand<DesktopOrder>('record_order_refund', {
    refund: {
      order_id: input.orderId,
      amount_rial: amountRial,
      payment_method: input.paymentMethod ?? 'cash',
      note: input.note?.trim() || null,
      paid_at: input.paidAt ?? null,
    },
  });
}

export interface DesktopPayment {
  id: string;
  order_id: string | null;
  direction: 'in' | 'out';
  amount_rial: number;
  payment_method: 'cash' | 'card' | 'transfer' | 'other';
  category: string | null;
  reference: string | null;
  note: string | null;
  paid_at: string;
  created_at: string;
}

export interface DesktopFinancialSummary {
  completed_orders_count: number;
  completed_revenue_rial: number;
  material_cost_rial: number;
  order_cost_rial: number;
  standalone_income_rial: number;
  gross_profit_rial: number;
  customer_receipts_rial: number;
  cash_outflows_rial: number;
  operating_expenses_rial: number;
  refunds_rial: number;
  net_profit_rial: number;
  outstanding_order_balance_rial: number;
}

export interface RecordDesktopCashOutflowInput {
  amountToman: number;
  category: string;
  note?: string;
  paidAt?: string;
  paymentMethod?: 'cash' | 'card' | 'transfer' | 'other';
}

export interface RecordDesktopCashInflowInput {
  amountToman: number;
  category: string;
  note?: string;
  paidAt?: string;
  paymentMethod?: 'cash' | 'card' | 'transfer' | 'other';
}

export interface DesktopOrderCost {
  id: string;
  order_id: string;
  cost_type: 'cutting' | 'engraving' | 'labor' | 'overhead' | 'other';
  description: string;
  amount_rial: number;
  created_at: string;
}

export interface SaveDesktopOrderCostInput {
  costType: DesktopOrderCost['cost_type'];
  description: string;
  amountToman: number;
}

export async function listOrderPayments(orderId: string): Promise<DesktopPayment[]> {
  if (!orderId.trim()) throw new Error('شناسه سفارش نامعتبر است.');
  return invokeCommand<DesktopPayment[]>('list_order_payments', { orderId });
}

export async function recordCashOutflow(input: RecordDesktopCashOutflowInput): Promise<DesktopPayment> {
  if (!Number.isSafeInteger(input.amountToman) || input.amountToman <= 0) {
    throw new Error('مبلغ هزینه باید عدد صحیح و بیشتر از صفر باشد.');
  }
  const amountRial = input.amountToman * 10;
  const category = input.category.trim();
  if (!Number.isSafeInteger(amountRial) || !category) {
    throw new Error('مبلغ یا دسته‌بندی هزینه نامعتبر است.');
  }
  return invokeCommand<DesktopPayment>('record_cash_outflow', {
    outflow: {
      amount_rial: amountRial,
      payment_method: input.paymentMethod ?? 'cash',
      category,
      reference: null,
      note: input.note?.trim() || null,
      paid_at: input.paidAt ?? null,
    },
  });
}

export async function listCashOutflows(): Promise<DesktopPayment[]> {
  return invokeCommand<DesktopPayment[]>('list_cash_outflows');
}

export async function recordCashInflow(input: RecordDesktopCashInflowInput): Promise<DesktopPayment> {
  if (!Number.isSafeInteger(input.amountToman) || input.amountToman <= 0) {
    throw new Error('مبلغ درآمد باید عدد صحیح و بیشتر از صفر باشد.');
  }
  const amountRial = input.amountToman * 10;
  const category = input.category.trim();
  if (!Number.isSafeInteger(amountRial) || !category) {
    throw new Error('مبلغ یا دسته‌بندی درآمد نامعتبر است.');
  }
  return invokeCommand<DesktopPayment>('record_cash_inflow', {
    inflow: {
      amount_rial: amountRial,
      payment_method: input.paymentMethod ?? 'cash',
      category,
      reference: null,
      note: input.note?.trim() || null,
      paid_at: input.paidAt ?? null,
    },
  });
}

export async function listCashInflows(): Promise<DesktopPayment[]> {
  return invokeCommand<DesktopPayment[]>('list_cash_inflows');
}

export async function replaceOrderCosts(orderId: string, costs: SaveDesktopOrderCostInput[]): Promise<DesktopOrderCost[]> {
  if (!orderId.trim()) throw new Error('شناسه سفارش نامعتبر است.');
  const normalized = costs.map((cost) => {
    const amountRial = Math.round(cost.amountToman * 10);
    if (!Number.isSafeInteger(amountRial) || amountRial < 0 || !cost.description.trim()) {
      throw new Error('هزینه سفارش نامعتبر است.');
    }
    return {
      order_id: orderId,
      cost_type: cost.costType,
      description: cost.description.trim(),
      amount_rial: amountRial,
    };
  });
  return invokeCommand<DesktopOrderCost[]>('replace_order_costs', { orderId, costs: normalized });
}

export async function listOrderCosts(orderId: string): Promise<DesktopOrderCost[]> {
  if (!orderId.trim()) throw new Error('شناسه سفارش نامعتبر است.');
  return invokeCommand<DesktopOrderCost[]>('list_order_costs', { orderId });
}


export async function getFinancialSummary(): Promise<DesktopFinancialSummary> {
  return invokeCommand<DesktopFinancialSummary>('get_financial_summary');
}

export function toTomanFromRial(amountRial: number): number {
  if (!Number.isSafeInteger(amountRial)) throw new Error('مبلغ ریالی نامعتبر است.');
  return Math.round(amountRial / 10);
}


export interface SaveDesktopMaterialInput {
  id?: string;
  name: string;
  materialType: string;
  thicknessMicrons: number | null;
  stockUnit: string;
  reorderLevelMilli: number;
  defaultUnitCostToman: number;
}
export interface InventoryMovementInput {
  materialId: string;
  quantityDeltaMilli: number;
  unitCostToman: number;
  movementType: 'purchase' | 'consumption' | 'adjustment';
  note?: string;
}
export async function createMaterial(
  input: SaveDesktopMaterialInput,
  openingStockMilli = 0,
): Promise<DesktopMaterial> {
  const costRial = Math.round(input.defaultUnitCostToman * 10);
  if (!Number.isSafeInteger(costRial) || costRial < 0) throw new Error('قیمت متریال خارج از محدوده مجاز است.');
  if (!Number.isSafeInteger(openingStockMilli) || openingStockMilli < 0) {
    throw new Error('موجودی اولیه باید عدد صحیح و نامنفی باشد.');
  }
  return invokeCommand<DesktopMaterial>('create_material_with_opening_stock', {
    material: {
      name: input.name.trim(), material_type: input.materialType.trim(),
      thickness_microns: input.thicknessMicrons, stock_unit: input.stockUnit,
      reorder_level_milli: input.reorderLevelMilli,
      default_unit_cost_rial: costRial,
    },
    openingStockMilli,
    note: openingStockMilli > 0 ? 'موجودی اولیه هنگام ایجاد متریال' : null,
  });
}
export async function updateMaterial(input: SaveDesktopMaterialInput & { id: string }): Promise<DesktopMaterial> {
  const costRial = Math.round(input.defaultUnitCostToman * 10);
  if (!Number.isSafeInteger(costRial) || costRial < 0) throw new Error('قیمت متریال خارج از محدوده مجاز است.');
  return invokeCommand<DesktopMaterial>('update_material', { material: {
    id: input.id, name: input.name.trim(), material_type: input.materialType.trim(),
    thickness_microns: input.thicknessMicrons, stock_unit: input.stockUnit,
    reorder_level_milli: input.reorderLevelMilli,
    default_unit_cost_rial: costRial,
  }});
}
export async function archiveMaterial(id: string): Promise<void> {
  return invokeCommand<void>('archive_material', { id });
}
export async function recordInventoryMovement(input: InventoryMovementInput): Promise<DesktopMaterial> {
  const quantityDelta = input.quantityDeltaMilli;
  if (!Number.isSafeInteger(quantityDelta) || quantityDelta === 0) {
    throw new Error('مقدار گردش انبار باید عدد صحیح و غیرصفر باشد.');
  }
  const unitCostRial = Math.round(input.unitCostToman * 10);
  if (!Number.isSafeInteger(unitCostRial) || unitCostRial < 0) {
    throw new Error('قیمت واحد نامعتبر است.');
  }
  return invokeCommand<DesktopMaterial>('record_inventory_movement', { movement: {
    material_id: input.materialId, quantity_delta_milli: quantityDelta,
    unit_cost_rial: unitCostRial, movement_type: input.movementType,
    reference_type: null, reference_id: null, note: input.note?.trim() || null,
  }});
}



export interface DesktopProduct {
  id: string;
  sku: string | null;
  name: string;
  description: string | null;
  specifications_json: string;
  material_id: string | null;
  material_quantity_milli: number | null;
  base_price_rial: number | null;
  created_at: string;
  updated_at: string;
}

export interface SaveDesktopProductInput {
  id?: string;
  sku?: string;
  name: string;
  description?: string;
  specificationsJson?: string;
  materialId?: string;
  materialQuantityMilli?: number;
  basePriceToman?: number;
}

function toProductPayload(input: SaveDesktopProductInput) {
  const name = input.name.trim();
  if (!name) throw new Error('نام محصول الزامی است.');
  const specs = input.specificationsJson?.trim() || '{}';
  let parsed: unknown;
  try { parsed = JSON.parse(specs); } catch { throw new Error('مشخصات محصول باید JSON معتبر باشد.'); }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('مشخصات محصول باید یک شیء JSON باشد.');
  }
  const basePriceRial = input.basePriceToman === undefined || input.basePriceToman === null
    ? null
    : input.basePriceToman * 10;
  if (basePriceRial !== null && (!Number.isSafeInteger(basePriceRial) || basePriceRial < 0)) {
    throw new Error('قیمت پایه محصول نامعتبر است.');
  }
  if (input.materialQuantityMilli !== undefined
    && (!Number.isSafeInteger(input.materialQuantityMilli) || input.materialQuantityMilli < 0)) {
    throw new Error('مقدار مصرف متریال نامعتبر است.');
  }
  return {
    sku: input.sku?.trim() || null,
    name,
    description: input.description?.trim() || null,
    specifications_json: JSON.stringify(parsed),
    material_id: input.materialId?.trim() || null,
    material_quantity_milli: input.materialQuantityMilli ?? null,
    base_price_rial: basePriceRial,
  };
}

export async function listProducts(search?: string): Promise<DesktopProduct[]> {
  return invokeCommand<DesktopProduct[]>('list_products', { search: search?.trim() || null });
}

export async function createProduct(input: SaveDesktopProductInput): Promise<DesktopProduct> {
  return invokeCommand<DesktopProduct>('create_product', { product: toProductPayload(input) });
}

export async function updateProduct(input: SaveDesktopProductInput & { id: string }): Promise<DesktopProduct> {
  if (!input.id.trim()) throw new Error('شناسه محصول نامعتبر است.');
  return invokeCommand<DesktopProduct>('update_product', {
    product: { id: input.id, ...toProductPayload(input) },
  });
}

export async function archiveProduct(id: string): Promise<void> {
  if (!id.trim()) throw new Error('شناسه محصول نامعتبر است.');
  return invokeCommand<void>('archive_product', { id });
}


export interface DxfPreviewPath {
  source_index: number;
  handle: string | null;
  entity_type: string;
  layer: string;
  instance_path: string[];
  closed: boolean;
  points: number[][];
}

export interface DxfPreviewReport {
  preview_version: string;
  file_name: string;
  unit: {
    code: number;
    name: string | null;
    millimeters_per_unit: number | null;
    is_resolved: boolean;
  };
  coordinate_space: string;
  tolerance_drawing_units: number;
  path_count: number;
  point_count: number;
  truncated: boolean;
  bounds: { min_x: number; min_y: number; max_x: number; max_y: number } | null;
  paths: DxfPreviewPath[];
  warnings: string[];
}

export async function previewDxf(
  filePath: string,
  unitOverrideCode?: number,
): Promise<DxfPreviewReport> {
  if (!filePath.trim()) throw new Error('مسیر فایل DXF خالی است.');
  return invokeCommand<DxfPreviewReport>('preview_dxf', {
    filePath,
    ...(unitOverrideCode === undefined ? {} : { unitOverrideCode }),
  });
}


export interface NestingSelectedFile {
  fileToken: string;
  fileName: string;
}

export interface NestingSelectedDirectory {
  directoryToken: string;
  directoryName: string;
}

export interface NestingFileInput {
  fileToken: string;
  quantity: number;
  unitOverrideCode?: number;
}

export interface NestingSettings {
  sheet_mode: 'fixed' | 'auto';
  bed_width_mm: number;
  bed_height_mm: number;
  sheet_width_mm: number;
  sheet_height_mm: number;
  edge_margin_mm: number;
  spacing_mm: number;
  rotation_step_degrees: number;
  tolerance_mm: number;
  max_candidates_per_part?: number;
  max_optimization_strategies?: number;
}

export interface NestingRunAccepted {
  job_id: string;
  status: 'accepted';
  schema_version: 'nesting-result-v1';
}

export interface NestingProgressEvent {
  job_id: string;
  job_type?: string;
  stage: string;
  percent: number;
  status: string;
  message?: string;
  snapshot?: NestingLiveSnapshot;
}

export interface NestingLiveSnapshot {
  sequence: number;
  strategy: string;
  placed_part_count: number;
  total_part_count: number;
  candidate_evaluations: number;
  sheet_count: number;
  material_area_mm2: number;
  sheets: NestingSheetResult[];
}

export interface NestingPlacedPart {
  source_file_name: string | null;
  source_entity_handle: string | null;
  source_layer: string;
  source_index: number | null;
  rotation_degrees: number;
  offset_x_mm: number;
  offset_y_mm: number;
  bounds_mm: [number, number, number, number];
  outer_points: Array<{ x_mm: number; y_mm: number }>;
  internal_voids: Array<Array<{ x_mm: number; y_mm: number }>>;
  operation_paths?: Array<{
    operation: 'VECTOR_ENGRAVE' | 'SCORE';
    source_layer: string;
    source_entity_handle: string | null;
    closed: boolean;
    points: Array<{ x_mm: number; y_mm: number }>;
  }>;
}

export interface NestingSheetResult {
  sheet_index: number;
  usable_bounds: { min_x_mm: number; min_y_mm: number; max_x_mm: number; max_y_mm: number };
  usable_area_mm2: number;
  material_area_mm2: number;
  waste_area_mm2: number;
  waste_percent: number;
  parts: NestingPlacedPart[];
}

export interface NestingRunResult {
  schema_version: 'nesting-result-v1';
  complete: boolean;
  accepted_snapshot?: boolean;
  candidate_evaluations: number;
  part_count: number;
  placed_part_count: number;
  unplaced_parts: Array<{ part_index: number; code: string; message: string }>;
  layout_diagnostics: Array<{ sheet_index: number; placement_index: number; code: string; message: string }>;
  source_files: Array<{
    file_name: string;
    unit_code: number;
    unit_name: string;
    source_entity_count: number;
    expanded_entity_count: number;
    rejected_entities: Array<Record<string, unknown>>;
    warnings: string[];
    ignored_entities?: Array<Record<string, unknown>>;
  }>;
  sheets: NestingSheetResult[];
  export_skipped_reason?: string | null;
  export_error?: string | null;
  export: null | {
    output_directory: string;
    manifest_file: string;
    total_entities: number;
    sheets: Array<{ sheet_index: number; file_name: string; entity_count: number; verified: boolean }>;
  };
}

export type NestingRpcEvent =
  | { method: 'job.progress'; params: NestingProgressEvent }
  | { method: 'job.result'; params: { job_id: string; result?: NestingRunResult; error?: string; status?: string } }
  | { method: string; params: Record<string, unknown> };

export async function pickNestingDxfFiles(): Promise<NestingSelectedFile[]> {
  return invokeCommand<NestingSelectedFile[]>('pick_nesting_dxf_files');
}

export interface NestingLayerInfo { layerName: string; entityCount: number; }

export async function inspectNestingFileLayers(fileToken: string): Promise<NestingLayerInfo[]> {
  if (!fileToken.trim()) throw new Error('شناسه فایل DXF نامعتبر است.');
  return invokeCommand<NestingLayerInfo[]>('inspect_nesting_file_layers', { fileToken });
}

export async function pickNestingOutputDirectory(): Promise<NestingSelectedDirectory | null> {
  return invokeCommand<NestingSelectedDirectory | null>('pick_nesting_output_directory');
}

export async function runNestingJob(input: {
  files: NestingFileInput[];
  settings: NestingSettings;
  operationMapping: Record<string, 'CUT' | 'VECTOR_ENGRAVE' | 'SCORE' | 'IGNORE'>;
  exportEnabled: boolean;
  outputDirectoryToken?: string;
  jobName?: string;
  exportMode?: 'preserve_source_layers_colors' | 'standardized_layers';
  standardCutLayer?: string;
  standardCutColorIndex?: number;
  standardEngraveLayer?: string;
  standardScoreLayer?: string;
}): Promise<NestingRunAccepted> {
  if (!input.files.length) throw new Error('حداقل یک فایل DXF انتخاب کنید.');
  return invokeCommand<NestingRunAccepted>('run_nesting_job', {
    files: input.files,
    settings: input.settings,
    operationMapping: input.operationMapping,
    exportEnabled: input.exportEnabled,
    outputDirectoryToken: input.outputDirectoryToken ?? null,
    jobName: input.jobName ?? 'nesting_job',
    exportMode: input.exportMode ?? 'preserve_source_layers_colors',
    standardCutLayer: input.standardCutLayer ?? 'LASER_CUT',
    standardCutColorIndex: input.standardCutColorIndex ?? 1,
    standardEngraveLayer: input.standardEngraveLayer ?? 'LASER_ENGRAVE',
    standardScoreLayer: input.standardScoreLayer ?? 'LASER_SCORE',
  });
}

export async function cancelNestingJob(jobId: string): Promise<{ job_id: string; cancelled: boolean }> {
  return invokeCommand('cancel_nesting_job', { jobId });
}

export async function acceptNestingLayout(
  jobId: string,
  snapshotSequence: number,
): Promise<{ job_id: string; snapshot_sequence: number; accepted: boolean }> {
  if (!jobId.trim()) throw new Error('شناسه عملیات چیدمان نامعتبر است.');
  if (!Number.isSafeInteger(snapshotSequence) || snapshotSequence < 1) {
    throw new Error('شناسه پیش‌نمایش چیدمان نامعتبر است.');
  }
  return invokeCommand('accept_nesting_layout', { jobId, snapshotSequence });
}

export async function getNestingEvents(): Promise<NestingRpcEvent[]> {
  return invokeCommand<NestingRpcEvent[]>('get_nesting_events');
}
