import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CustomersView } from './components/customers/CustomersView';
import { NestingView } from './components/nesting/NestingView';
import { DenavandConnectionView } from './components/denavand/DenavandConnectionView';
import { DashboardView } from './components/dashboard/DashboardView';
import { DxfCalculatorView } from './components/dxf/DxfCalculatorView';
import { FinanceView } from './components/finance/FinanceView';
import { InventoryView } from './components/inventory/InventoryView';
import { Header } from './components/layout/Header';
import { Sidebar } from './components/layout/Sidebar';
import { MachinesView } from './components/machines/MachinesView';
import { OrdersView } from './components/orders/OrdersView';
import { ProductsView } from './components/products/ProductsView';
import { Toast, type ToastMessage } from './components/ui/Toast';
import { archiveCustomer, archiveMaterial, archiveProduct, createCustomer, createMaterial, createOrder, createProduct, deleteProfile, getFinancialSummary, listCashOutflows, listCashInflows, listOrderCosts, replaceOrderCosts, recordCashInflow, listCustomers, listMaterials, listOrderPayments, listOrders, listProducts, listProfiles, recordCashOutflow, recordInventoryMovement, recordOrderPayment, recordOrderRefund, saveProfile, toTomanFromRial, updateCustomer, updateMaterial, updateOrder, updateOrderStatus, updateProduct, type DesktopFinancialSummary, type DesktopOrderCost, type DesktopMaterial, type DesktopOrder, type DesktopProduct, type PersistentProfile, type SaveDesktopProductInput } from './services/desktopApi';
import type {
  ActivityItem,
  ConsumptionLog,
  Customer,
  Machine,
  MaterialItem,
  NavSection,
  Order,
  OrderStatus,
  Transaction,
} from './types/lasercalc';
import { createId, toPersianDigits } from './utils/formatters';

const THEME_STORAGE_KEY = 'lasercalc_theme';

function mapDesktopOrder(order: DesktopOrder, costs: DesktopOrderCost[] = []): Order {
  const status: OrderStatus =
    order.status === 'draft' || order.status === 'confirmed'
      ? 'new'
      : order.status === 'cancelled'
        ? 'cancelled'
        : order.status;
  return {
    id: order.id,
    orderNumber: order.order_number,
    customerId: order.customer_id ?? '',
    description: order.items.map((item) => item.description).join('، '),
    date: order.created_at.slice(0, 10),
    totalAmount: toTomanFromRial(order.total_rial),
    depositAmount: toTomanFromRial(order.paid_rial),
    paidAmount: toTomanFromRial(order.paid_rial),
    materialCost: toTomanFromRial(order.items.reduce((sum, item) => sum + item.material_cost_rial, 0)),
    materialRequirements: order.items.flatMap((item) => item.materials.map((material) => ({
      materialId: material.material_id,
      quantityMilli: material.quantity_milli,
    }))),
    laserServiceCost: toTomanFromRial(costs.filter((cost) => cost.cost_type === 'cutting' || cost.cost_type === 'engraving').reduce((sum, cost) => sum + cost.amount_rial, 0)),
    otherCost: toTomanFromRial(costs.filter((cost) => cost.cost_type === 'labor' || cost.cost_type === 'overhead' || cost.cost_type === 'other').reduce((sum, cost) => sum + cost.amount_rial, 0)),
    status,
    source: 'manual',
  };
}

export default function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    if (typeof window === 'undefined') return 'dark';
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    return saved === 'light' ? 'light' : 'dark';
  });

  const [activeSection, setActiveSection] = useState<NavSection>('dashboard');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Operational records are loaded from the local SQLite database.
  const [machines, setMachines] = useState<Machine[]>([]);
  const [machinesLoading, setMachinesLoading] = useState(false);
  const [machinesError, setMachinesError] = useState<string | null>(null);
  const [persistentOrders, setPersistentOrders] = useState<Order[]>([]);
  const [persistentOrderRecords, setPersistentOrderRecords] = useState<DesktopOrder[]>([]);
  const [persistentCustomers, setPersistentCustomers] = useState<Customer[]>([]);
  const [persistentMaterials, setPersistentMaterials] = useState<DesktopMaterial[]>([]);
  const [persistentProducts, setPersistentProducts] = useState<DesktopProduct[]>([]);
  const [productsLoading, setProductsLoading] = useState(false);
  const [productsError, setProductsError] = useState<string | null>(null);
  const [inventoryLoading, setInventoryLoading] = useState(false);
  const [inventoryError, setInventoryError] = useState<string | null>(null);
  const [ordersLoading, setOrdersLoading] = useState(false);
  const [ordersError, setOrdersError] = useState<string | null>(null);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [financialSummary, setFinancialSummary] = useState<DesktopFinancialSummary | null>(null);
  const [financeLoading, setFinanceLoading] = useState(false);
  const [financeError, setFinanceError] = useState<string | null>(null);
  const [activities, setActivities] = useState<ActivityItem[]>([]);

  const [orderPrefill, setOrderPrefill] = useState<{
    description: string;
    totalAmount: number;
    laserServiceCost: number;
  } | null>(null);

  const [toast, setToast] = useState<ToastMessage | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  // Sync Tailwind v4 `.dark` class on <html>
  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage quota errors
    }
  }, [theme]);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    };
  }, []);

  const loadPersistentMachines = useCallback(async () => {
    setMachinesLoading(true);
    setMachinesError(null);
    try {
      const profiles = await listProfiles('machine');
      setMachines(profiles.map((profile) => {
        const payload = profile.payload as Partial<Machine>;
        return {
          id: profile.id,
          name: profile.name,
          workWidthCm: Number(payload.workWidthCm ?? 60),
          workHeightCm: Number(payload.workHeightCm ?? 90),
          powerWatts: Number(payload.powerWatts ?? 100),
          cutSpeedMmPerSec: Number(payload.cutSpeedMmPerSec ?? 22),
          engraveSpeedMmPerSec: Number(payload.engraveSpeedMmPerSec ?? 300),
          laserRateTomanPerMeter: Number(payload.laserRateTomanPerMeter ?? 0),
          isDefault: profile.isDefault,
          notes: typeof payload.notes === 'string' ? payload.notes : undefined,
        };
      }));
    } catch (error) {
      setMachinesError(error instanceof Error ? error.message : 'بارگذاری دستگاه‌ها ناموفق بود.');
      throw error;
    } finally {
      setMachinesLoading(false);
    }
  }, []);

  const loadPersistentOrders = useCallback(async () => {
    setOrdersLoading(true);
    setOrdersError(null);
    try {
      const [apiOrders, apiCustomers, apiMaterials] = await Promise.all([
        listOrders(), listCustomers(), listMaterials(),
      ]);
      const costGroups = await Promise.all(apiOrders.map((order) => listOrderCosts(order.id)));
      const costsByOrder = new Map(apiOrders.map((order, index) => [order.id, costGroups[index]]));
      setPersistentMaterials(apiMaterials);
      setPersistentOrderRecords(apiOrders);
      setPersistentOrders(apiOrders.map((order) => mapDesktopOrder(order, costsByOrder.get(order.id) ?? [])));
      setPersistentCustomers(apiCustomers.map((customer) => ({
        id: customer.id,
        name: customer.full_name,
        phone: customer.phone ?? '',
        notes: customer.notes ?? undefined,
        createdAt: customer.created_at.slice(0, 10),
      })));
    } catch (error) {
      setOrdersError(error instanceof Error ? error.message : 'بارگذاری سفارش‌ها ناموفق بود.');
    } finally {
      setOrdersLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeSection === 'orders' || activeSection === 'customers') void loadPersistentOrders();
  }, [activeSection, loadPersistentOrders]);

  useEffect(() => {
    if (activeSection === 'machines') {
      void loadPersistentMachines().catch((error) => setToast({ id: Date.now(), text: error instanceof Error ? error.message : 'بارگذاری دستگاه‌ها ناموفق بود.', tone: 'info' }));
    }
  }, [activeSection, loadPersistentMachines]);

  useEffect(() => {
    const refreshProfiles = () => {
      void loadPersistentMachines().catch((error) => setToast({
        id: Date.now(),
        text: error instanceof Error ? error.message : 'بارگذاری مجدد پروفایل دستگاه ناموفق بود.',
        tone: 'info',
      }));
    };
    window.addEventListener('lasercalc:profiles-updated', refreshProfiles);
    return () => window.removeEventListener('lasercalc:profiles-updated', refreshProfiles);
  }, [loadPersistentMachines]);

  const loadPersistentProducts = useCallback(async () => {
    setProductsLoading(true);
    setProductsError(null);
    try {
      const [products, materials] = await Promise.all([listProducts(), listMaterials()]);
      setPersistentProducts(products);
      setPersistentMaterials(materials);
    } catch (error) {
      setProductsError(error instanceof Error ? error.message : 'بارگذاری محصولات ناموفق بود.');
    } finally {
      setProductsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeSection === 'products') void loadPersistentProducts();
  }, [activeSection, loadPersistentProducts]);

  const loadPersistentInventory = useCallback(async () => {
    setInventoryLoading(true);
    setInventoryError(null);
    try {
      setPersistentMaterials(await listMaterials());
    } catch (error) {
      setInventoryError(error instanceof Error ? error.message : 'بارگذاری انبار ناموفق بود.');
    } finally {
      setInventoryLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeSection === 'inventory') void loadPersistentInventory();
  }, [activeSection, loadPersistentInventory]);

  const loadPersistentFinance = useCallback(async () => {
    setFinanceLoading(true);
    setFinanceError(null);
    try {
      const [apiOrders, apiCustomers, outflows, cashInflows, summary] = await Promise.all([
        listOrders(), listCustomers(), listCashOutflows(), listCashInflows(), getFinancialSummary(),
      ]);
      const [paymentGroups, costGroups] = await Promise.all([
        Promise.all(apiOrders.map((order) => listOrderPayments(order.id))),
        Promise.all(apiOrders.map((order) => listOrderCosts(order.id))),
      ]);
      const orderById = new Map(apiOrders.map((order) => [order.id, order]));
      const costsByOrder = new Map(apiOrders.map((order, index) => [order.id, costGroups[index]]));
      const orderPayments = paymentGroups.flat();
      const incoming = orderPayments.filter((payment) => payment.direction === 'in').map((payment): Transaction => {
        const order = payment.order_id ? orderById.get(payment.order_id) : undefined;
        const orderDescription = order?.items
          .map((item) => item.description.trim())
          .filter(Boolean)
          .join('، ');
        const orderLabel = [
          order?.order_number ? `سفارش ${order.order_number}` : '',
          orderDescription,
        ].filter(Boolean).join(' — ');
        return {
          id: payment.id,
          date: payment.paid_at.slice(0, 10),
          type: 'income',
          amount: toTomanFromRial(payment.amount_rial),
          title: [
            payment.note?.trim(),
            orderLabel ? `دریافت ${orderLabel}` : '',
          ].filter(Boolean).join(' — ') || 'دریافت سفارش',
          description: [
            payment.note?.trim(),
            orderDescription,
          ].filter(Boolean).join(' — ') || undefined,
          paymentType: 'partial',
          customerId: order?.customer_id ?? undefined,
          orderId: payment.order_id ?? undefined,
        };
      });
      const standaloneIncome = cashInflows.map((payment): Transaction => ({
        id: payment.id,
        date: payment.paid_at.slice(0, 10),
        type: 'income',
        amount: toTomanFromRial(payment.amount_rial),
        title: payment.note?.trim() || 'درآمد مستقل',
        description: payment.note ?? undefined,
      }));
      const refunds = orderPayments.filter((payment) => payment.direction === 'out' && payment.category === 'refund').map((payment): Transaction => {
        const order = payment.order_id ? orderById.get(payment.order_id) : undefined;
        return {
          id: payment.id,
          date: payment.paid_at.slice(0, 10),
          type: 'refund',
          amount: toTomanFromRial(payment.amount_rial),
          title: 'بازپرداخت سفارش',
          description: payment.note?.trim() || order?.order_number || undefined,
          expenseCategory: 'other',
          orderId: payment.order_id ?? undefined,
        };
      });
      const outgoing = outflows.filter((payment) => payment.category !== 'refund').map((payment): Transaction => {
        const category = payment.category === 'material_purchase'
          ? 'materials'
          : ['maintenance', 'electricity', 'workshop', 'tools', 'other'].includes(payment.category ?? '')
            ? payment.category as NonNullable<Transaction['expenseCategory']>
            : 'other';
        return {
          id: payment.id,
          date: payment.paid_at.slice(0, 10),
          type: 'expense',
          amount: toTomanFromRial(payment.amount_rial),
          title: payment.note?.trim() || 'هزینه ثبت‌شده',
          description: payment.note ?? undefined,
          expenseCategory: category,
        };
      });
      setPersistentOrderRecords(apiOrders);
      setPersistentOrders(apiOrders.map((order) => mapDesktopOrder(order, costsByOrder.get(order.id) ?? [])));
      setPersistentCustomers(apiCustomers.map((customer) => ({
        id: customer.id,
        name: customer.full_name,
        phone: customer.phone ?? '',
        notes: customer.notes ?? undefined,
        createdAt: customer.created_at.slice(0, 10),
      })));
      setTransactions([...incoming, ...standaloneIncome, ...outgoing, ...refunds].sort((a, b) => b.date.localeCompare(a.date)));
      setFinancialSummary(summary);
    } catch (error) {
      setFinanceError(error instanceof Error ? error.message : 'بارگذاری اطلاعات مالی ناموفق بود.');
    } finally {
      setFinanceLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeSection === 'finance') void loadPersistentFinance();
  }, [activeSection, loadPersistentFinance]);

  useEffect(() => {
    if (activeSection === 'dashboard') {
      void loadPersistentFinance();
      void loadPersistentInventory();
    }
  }, [activeSection, loadPersistentFinance, loadPersistentInventory]);

  const notify = useCallback((text: string, tone: 'success' | 'info' = 'success') => {
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    setToast({ id: Date.now(), text, tone });
    toastTimerRef.current = window.setTimeout(() => {
      setToast(null);
    }, 3600);
  }, []);

  const pushActivity = useCallback((title: string, detail: string, section: NavSection) => {
    setActivities((prev) => [
      { id: createId('act'), title, detail, timeLabel: 'همین الان', section },
      ...prev.slice(0, 11),
    ]);
  }, []);

  // Derived summaries
  const openOrdersCount = useMemo(
    () => persistentOrders.filter((o) => o.status === 'new' || o.status === 'in_progress').length,
    [persistentOrders],
  );

  const lowStockCount = useMemo(
    () => persistentMaterials.filter((m) => m.stock_quantity_milli <= m.reorder_level_milli).length,
    [persistentMaterials],
  );

  const dashboardMaterials = useMemo<MaterialItem[]>(() => persistentMaterials.map((material) => ({
    id: material.id,
    name: material.name,
    category: 'سایر',
    thicknessMm: material.thickness_microns === null ? 0 : material.thickness_microns / 1000,
    sheetWidthCm: 0,
    sheetHeightCm: 0,
    fullSheets: material.stock_quantity_milli / 1000,
    purchasePricePerSheet: toTomanFromRial(material.default_unit_cost_rial),
    lowStockThreshold: material.reorder_level_milli / 1000,
    wasteAreaSqCm: 0,
    remnants: [],
  })), [persistentMaterials]);

  const currentMonthKey = (() => {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
  })();

  const monthlyTransactions = useMemo(
    () => transactions.filter((transaction) => transaction.date.startsWith(currentMonthKey)),
    [transactions, currentMonthKey],
  );

  const monthlyRevenue = useMemo(
    () => monthlyTransactions.filter((t) => t.type === 'income').reduce((s, t) => s + t.amount, 0),
    [monthlyTransactions],
  );

  const monthlyExpenses = useMemo(
    () => monthlyTransactions
      .filter((t) => t.type === 'expense' || t.type === 'refund')
      .reduce((s, t) => s + t.amount, 0),
    [monthlyTransactions],
  );

  // Machine profiles are persisted in SQLite and shared with DXF calculations.
  const persistMachineProfiles = async (next: Machine[]) => {
    const current = await listProfiles('machine');
    const currentById = new Map(current.map((profile) => [profile.id, profile]));
    // Clear old defaults first to satisfy SQLite's one-default-per-category index.
    for (const profile of current) {
      const replacement = next.find((machine) => machine.id === profile.id);
      if (profile.isDefault && (!replacement || !replacement.isDefault)) {
        await saveProfile({ ...profile, isDefault: false });
      }
    }
    for (const machine of next) {
      const profile: PersistentProfile = {
        id: machine.id,
        category: 'machine',
        name: machine.name,
        payload: {
          workWidthCm: machine.workWidthCm,
          workHeightCm: machine.workHeightCm,
          powerWatts: machine.powerWatts,
          cutSpeedMmPerSec: machine.cutSpeedMmPerSec,
          engraveSpeedMmPerSec: machine.engraveSpeedMmPerSec,
          laserRateTomanPerMeter: machine.laserRateTomanPerMeter ?? 0,
          notes: machine.notes ?? null,
        },
        isDefault: machine.isDefault,
      };
      const previous = currentById.get(machine.id);
      if (!previous || JSON.stringify(previous) !== JSON.stringify(profile)) {
        await saveProfile(profile);
      }
    }
    for (const profile of current) {
      if (!next.some((machine) => machine.id === profile.id)) {
        await deleteProfile('machine', profile.id);
      }
    }
  };

  const handleSaveMachine = async (payload: Omit<Machine, 'id'> & { id?: string }) => {
    const id = payload.id ?? createId('machine');
    let next = [...machines.filter((machine) => machine.id !== id), { ...payload, id }];
    if (payload.isDefault) next = next.map((machine) => ({ ...machine, isDefault: machine.id === id }));
    if (next.length > 0 && !next.some((machine) => machine.isDefault)) {
      next = next.map((machine, index) => ({ ...machine, isDefault: index === 0 }));
    }
    await persistMachineProfiles(next);
    await loadPersistentMachines();
    notify(payload.id ? 'دستگاه در SQLite به‌روزرسانی شد.' : 'دستگاه در SQLite ثبت شد.');
  };

  const handleSetDefaultMachine = async (machineId: string) => {
    const next = machines.map((machine) => ({ ...machine, isDefault: machine.id === machineId }));
    await persistMachineProfiles(next);
    await loadPersistentMachines();
    notify('دستگاه پیش‌فرض در SQLite ذخیره شد.');
  };

  const handleDeleteMachine = async (machineId: string) => {
    const next = machines.filter((machine) => machine.id !== machineId);
    if (next.length > 0 && !next.some((machine) => machine.isDefault)) {
      next[0] = { ...next[0], isDefault: true };
    }
    await persistMachineProfiles(next);
    await loadPersistentMachines();
    notify('دستگاه از SQLite حذف شد.', 'info');
  };

  const handleSaveProduct = async (payload: SaveDesktopProductInput) => {
    if (payload.id) await updateProduct({ ...payload, id: payload.id });
    else await createProduct(payload);
    await loadPersistentProducts();
    notify(payload.id ? 'محصول در SQLite به‌روزرسانی شد.' : 'محصول در SQLite ثبت شد.');
  };

  const handleArchiveProduct = async (productId: string) => {
    await archiveProduct(productId);
    await loadPersistentProducts();
    notify('محصول بایگانی شد.', 'info');
  };

  // Inventory is backed exclusively by the persistent SQLite repository.
  const handleSaveInventoryMaterial = async (payload: {
    id?: string; name: string; materialType: string; thicknessMicrons: number | null;
    stockUnit: string; reorderLevelMilli: number; defaultUnitCostToman: number;
    openingStockSheets: number;
  }) => {
    if (payload.id) {
      await updateMaterial({ ...payload, id: payload.id });
    } else {
      await createMaterial(payload, Math.round(payload.openingStockSheets * 1000));
    }
    await loadPersistentInventory();
    notify(payload.id ? 'متریال در SQLite به‌روزرسانی شد.' : 'متریال در SQLite ثبت شد.');
  };

  const handleInventoryMovement = async (payload: {
    materialId: string; quantitySheets: number; note: string; movementType: 'purchase' | 'consumption';
  }) => {
    const material = persistentMaterials.find((item) => item.id === payload.materialId);
    if (!material) throw new Error('متریال در انبار پیدا نشد.');
    const delta = Math.round(payload.quantitySheets * 1000) * (payload.movementType === 'purchase' ? 1 : -1);
    await recordInventoryMovement({
      materialId: payload.materialId,
      quantityDeltaMilli: delta,
      unitCostToman: toTomanFromRial(material.default_unit_cost_rial),
      movementType: payload.movementType,
      note: payload.note,
    });
    await loadPersistentInventory();
    notify(payload.movementType === 'purchase' ? 'ورود موجودی در دفتر انبار ثبت شد.' : 'مصرف در دفتر انبار ثبت شد.');
  };

  const handleArchiveInventoryMaterial = async (materialId: string) => {
    await archiveMaterial(materialId);
    await loadPersistentInventory();
    notify('متریال بایگانی شد؛ سوابق قبلی حفظ شده‌اند.', 'info');
  };

  // Customer records are stored in SQLite; the UI never mutates a local customer copy.
  const handleSaveCustomer = async (
    payload: Omit<Customer, 'id' | 'createdAt'> & { id?: string },
  ) => {
    try {
      const input = {
        fullName: payload.name,
        phone: payload.phone,
        notes: payload.notes,
      };
      if (payload.id) {
        await updateCustomer({ ...input, id: payload.id });
      } else {
        await createCustomer(input);
      }
      await loadPersistentOrders();
      notify(payload.id ? 'اطلاعات مشتری در پایگاه داده به‌روزرسانی شد.' : 'مشتری در پایگاه داده ثبت شد.');
    } catch (error) {
      notify(error instanceof Error ? error.message : 'ذخیره مشتری ناموفق بود.', 'info');
    }
  };

  const handleDeleteCustomer = async (customerId: string) => {
    try {
      await archiveCustomer(customerId);
      await loadPersistentOrders();
      notify('مشتری بایگانی شد؛ سوابق سفارش‌ها حفظ شده‌اند.', 'info');
    } catch (error) {
      throw new Error(error instanceof Error ? error.message : 'بایگانی مشتری ناموفق بود.');
    }
  };

  // Handlers: Orders — all reads and writes go through the persistent SQLite repository.
  const handleSaveOrder = async (
    payload: Omit<Order, 'id' | 'orderNumber'> & { id?: string },
  ) => {
    try {
      if (payload.id) {
        const updated = await updateOrder({
          id: payload.id,
          customerId: payload.customerId || null,
          description: payload.description,
          totalToman: payload.totalAmount,
          materials: payload.materialRequirements ?? [],
        });
        await replaceOrderCosts(updated.id, [
          { costType: 'cutting', description: 'هزینه خدمات برش و حکاکی', amountToman: payload.laserServiceCost },
          { costType: 'other', description: 'سایر هزینه‌های مستقیم سفارش', amountToman: payload.otherCost },
        ]);
        if (payload.depositAmount > 0) {
          await recordOrderPayment({
            orderId: updated.id,
            amountToman: payload.depositAmount,
            note: 'بیعانه سفارش',
            paymentMethod: 'cash',
          });
        }
        await loadPersistentOrders();
        notify(`سفارش ${updated.order_number} به‌روزرسانی شد.`);
        return;
      }
      if (payload.depositAmount > payload.totalAmount) {
        throw new Error('بیعانه نمی‌تواند از مبلغ کل سفارش بیشتر باشد.');
      }
      if (payload.status === 'cancelled' && payload.depositAmount > 0) {
        throw new Error('برای سفارش دارای بیعانه، ابتدا فرایند بازپرداخت لازم است؛ سفارش لغو نشد.');
      }
      const created = await createOrder({
        customerId: payload.customerId || null,
        description: payload.description,
        totalToman: payload.totalAmount,
        materials: payload.materialRequirements ?? [],
      });
      await replaceOrderCosts(created.id, [
        { costType: 'cutting', description: 'هزینه خدمات برش و حکاکی', amountToman: payload.laserServiceCost },
        { costType: 'other', description: 'سایر هزینه‌های مستقیم سفارش', amountToman: payload.otherCost },
      ]);
      if (payload.depositAmount > 0) {
        await recordOrderPayment({
          orderId: created.id,
          amountToman: payload.depositAmount,
          note: 'بیعانه سفارش',
          paymentMethod: 'cash',
        });
      }
      const current = payload.status;
      if (current === 'in_progress' || current === 'completed' || current === 'cancelled') {
        await transitionDesktopOrder(created, current);
      }
      await loadPersistentOrders();
      notify(`سفارش ${created.order_number} در پایگاه داده ذخیره شد.`);
    } catch (error) {
      await loadPersistentOrders();
      notify(error instanceof Error ? error.message : 'ثبت سفارش ناموفق بود.', 'info');
    }
  };

  const transitionDesktopOrder = async (order: DesktopOrder, target: OrderStatus) => {
    if (target === 'new') return;
    const sequence: DesktopOrder['status'][] =
      target === 'in_progress'
        ? ['confirmed', 'in_progress']
        : target === 'completed'
          ? ['confirmed', 'in_progress', 'completed']
          : ['cancelled'];
    let current = order.status;
    for (const next of sequence) {
      if (current === next) continue;
      const allowed =
        (current === 'draft' && (next === 'confirmed' || next === 'cancelled')) ||
        (current === 'confirmed' && (next === 'in_progress' || next === 'cancelled')) ||
        (current === 'in_progress' && next === 'completed');
      if (!allowed) {
        throw new Error(`تغییر وضعیت سفارش از «${current}» به «${next}» مجاز نیست.`);
      }
      await updateOrderStatus(order.id, next);
      current = next;
    }
  };

  const handleUpdateOrderStatus = async (orderId: string, status: OrderStatus) => {
    try {
      const record = persistentOrderRecords.find((order) => order.id === orderId);
      if (!record) throw new Error('سفارش در پایگاه داده پیدا نشد.');
      await transitionDesktopOrder(record, status);
      await loadPersistentOrders();
      notify('وضعیت سفارش در پایگاه داده به‌روزرسانی شد.');
    } catch (error) {
      notify(error instanceof Error ? error.message : 'تغییر وضعیت سفارش ناموفق بود.', 'info');
    }
  };

  const handleRecordOrderPayment = async (orderId: string, amount: number, note: string) => {
    try {
      await recordOrderPayment({ orderId, amountToman: amount, note, paymentMethod: 'cash' });
      await loadPersistentOrders();
      notify('پرداخت در پایگاه داده ثبت شد.');
    } catch (error) {
      notify(error instanceof Error ? error.message : 'ثبت پرداخت ناموفق بود.', 'info');
    }
  };

  const handleRecordOrderRefund = async (orderId: string, amount: number, note: string) => {
    try {
      await recordOrderRefund({ orderId, amountToman: amount, note, paymentMethod: 'cash' });
      await Promise.all([loadPersistentOrders(), loadPersistentFinance()]);
      notify('بازپرداخت در دفتر مالی SQLite ثبت شد.');
    } catch (error) {
      await Promise.all([loadPersistentOrders(), loadPersistentFinance()]);
      throw error;
    }
  };

  // Finance entries are immutable ledger records stored in SQLite.
  const handleAddTransaction = async (tx: Omit<Transaction, 'id'>) => {
    try {
      const paidAt = `${tx.date}T12:00:00Z`;
      const note = [tx.title, tx.description].filter(Boolean).join(' — ');
      if (tx.type === 'income') {
        if (tx.orderId) {
          await recordOrderPayment({
            orderId: tx.orderId,
            amountToman: tx.amount,
            note,
            paidAt,
            paymentMethod: 'cash',
          });
        } else {
          await recordCashInflow({
            amountToman: tx.amount,
            category: 'other_income',
            note,
            paidAt,
            paymentMethod: 'cash',
          });
        }
      } else {
        await recordCashOutflow({
          amountToman: tx.amount,
          category: tx.expenseCategory === 'materials' ? 'material_purchase' : tx.expenseCategory ?? 'other',
          note,
          paidAt,
          paymentMethod: 'cash',
        });
      }
      await loadPersistentFinance();
      notify(tx.type === 'income' ? 'دریافتی در دفتر مالی SQLite ثبت شد.' : 'هزینه در دفتر مالی SQLite ثبت شد.');
      pushActivity(tx.type === 'income' ? 'ثبت دریافتی' : 'ثبت هزینه', tx.title, 'finance');
    } catch (error) {
      notify(error instanceof Error ? error.message : 'ثبت تراکنش ناموفق بود.', 'info');
    }
  };

  return (
    <div className="min-h-screen flex bg-[#f4f5f7] dark:bg-[#0d1014] text-slate-900 dark:text-[#edf0f5]">
      <Sidebar
        activeSection={activeSection}
        onSelect={(section) => {
          setActiveSection(section);
          if (section !== 'orders') setOrderPrefill(null);
        }}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        openOrdersCount={openOrdersCount}
        lowStockCount={lowStockCount}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <Header
          activeSection={activeSection}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          onQuickDxf={() => setActiveSection('dxf')}
        />

        <main className="flex-1 min-w-0 w-full p-4 sm:p-6 lg:p-8 max-w-[1440px] mx-auto">
          {activeSection === 'dashboard' && (
            <DashboardView
              orders={persistentOrders}
              customers={persistentCustomers}
              materials={dashboardMaterials}
              monthlyRevenue={monthlyRevenue}
              monthlyProfit={monthlyRevenue - monthlyExpenses}
              activities={activities}
              loading={financeLoading || inventoryLoading}
              error={[financeError, inventoryError].filter(Boolean).join(' — ') || null}
              onRetry={() => { void Promise.all([loadPersistentFinance(), loadPersistentInventory()]); }}
              onNavigate={setActiveSection}
            />
          )}

          {activeSection === 'dxf' && <DxfCalculatorView />}

          {activeSection === 'nesting' && <NestingView />}

          {activeSection === 'denavand' && <DenavandConnectionView />}

          {activeSection === 'orders' && (
            <OrdersView
              key={orderPrefill ? orderPrefill.description : 'orders-default'}
              orders={persistentOrders}
              customers={persistentCustomers}
              materials={persistentMaterials}
              loading={ordersLoading}
              error={ordersError}
              onRetry={() => void loadPersistentOrders()}
              editableOrderIds={persistentOrderRecords
                .filter((order) => order.status === 'draft' && order.paid_rial === 0)
                .map((order) => order.id)}
              onSaveOrder={handleSaveOrder}
              onUpdateStatus={handleUpdateOrderStatus}
              onRecordPayment={handleRecordOrderPayment}
              onRecordRefund={handleRecordOrderRefund}
              prefillOrder={orderPrefill}
              onClearPrefill={() => setOrderPrefill(null)}
            />
          )}

          {activeSection === 'machines' && (
            <MachinesView
              machines={machines}
              loading={machinesLoading}
              loadError={machinesError}
              onRetry={() => void loadPersistentMachines()}
              onSaveMachine={handleSaveMachine}
              onSetDefault={handleSetDefaultMachine}
              onDeleteMachine={handleDeleteMachine}
            />
          )}

          {activeSection === 'products' && (
            <ProductsView
              products={persistentProducts}
              materials={persistentMaterials}
              loading={productsLoading}
              error={productsError}
              onRetry={() => void loadPersistentProducts()}
              onSaveProduct={handleSaveProduct}
              onArchiveProduct={handleArchiveProduct}
            />
          )}

          {activeSection === 'customers' && (
            <CustomersView
              customers={persistentCustomers}
              orders={persistentOrders}
              loading={ordersLoading}
              error={ordersError}
              onRetry={() => void loadPersistentOrders()}
              onSaveCustomer={handleSaveCustomer}
              onDeleteCustomer={handleDeleteCustomer}
            />
          )}

          {activeSection === 'inventory' && (
            <InventoryView
              materials={persistentMaterials}
              loading={inventoryLoading}
              error={inventoryError}
              onRetry={() => void loadPersistentInventory()}
              onSaveMaterial={handleSaveInventoryMaterial}
              onRecordMovement={handleInventoryMovement}
              onArchiveMaterial={handleArchiveInventoryMaterial}
            />
          )}

          {activeSection === 'finance' && (
            <FinanceView
              transactions={transactions}
              orders={persistentOrders}
              customers={persistentCustomers}
              financialSummary={financialSummary}
              loading={financeLoading}
              error={financeError}
              onRetry={() => void loadPersistentFinance()}
              onAddTransaction={handleAddTransaction}
            />
          )}
        </main>
      </div>

      <Toast toast={toast} onDismiss={() => setToast(null)} />
    </div>
  );
}
