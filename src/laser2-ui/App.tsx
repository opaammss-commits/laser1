import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CustomersView } from './components/customers/CustomersView';
import { DashboardView } from './components/dashboard/DashboardView';
import { DxfCalculatorView } from './components/dxf/DxfCalculatorView';
import { FinanceView } from './components/finance/FinanceView';
import { InventoryView } from './components/inventory/InventoryView';
import { Header } from './components/layout/Header';
import { Sidebar } from './components/layout/Sidebar';
import { MachinesView } from './components/machines/MachinesView';
import { OrdersView } from './components/orders/OrdersView';
import { Toast, type ToastMessage } from './components/ui/Toast';
import { archiveCustomer, archiveMaterial, createCustomer, createMaterial, createOrder, getFinancialSummary, listCashOutflows, listCustomers, listMaterials, listOrderPayments, listOrders, recordCashOutflow, recordInventoryMovement, recordOrderPayment, toTomanFromRial, updateCustomer, updateMaterial, updateOrder, updateOrderStatus, type DesktopFinancialSummary, type DesktopMaterial, type DesktopOrder, type DesktopPayment } from './services/desktopApi';
import {
  INITIAL_ACTIVITIES,
  INITIAL_CONSUMPTION_LOGS,
  INITIAL_CUSTOMERS,
  INITIAL_MACHINES,
  INITIAL_MATERIALS,
  INITIAL_ORDERS,
} from './data/mockData';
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

function mapDesktopOrder(order: DesktopOrder): Order {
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
    laserServiceCost: 0,
    otherCost: 0,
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

  // Separated mock domain state (ready to connect to Tauri backend commands later)
  const [machines, setMachines] = useState<Machine[]>(INITIAL_MACHINES);
  const [materials, setMaterials] = useState<MaterialItem[]>(INITIAL_MATERIALS);
  const [consumptionLogs, setConsumptionLogs] = useState<ConsumptionLog[]>(
    INITIAL_CONSUMPTION_LOGS,
  );
  const [customers] = useState<Customer[]>(INITIAL_CUSTOMERS);
  const [orders, setOrders] = useState<Order[]>(INITIAL_ORDERS);
  const [persistentOrders, setPersistentOrders] = useState<Order[]>([]);
  const [persistentOrderRecords, setPersistentOrderRecords] = useState<DesktopOrder[]>([]);
  const [persistentCustomers, setPersistentCustomers] = useState<Customer[]>([]);
  const [persistentMaterials, setPersistentMaterials] = useState<DesktopMaterial[]>([]);
  const [inventoryLoading, setInventoryLoading] = useState(false);
  const [inventoryError, setInventoryError] = useState<string | null>(null);
  const [ordersLoading, setOrdersLoading] = useState(false);
  const [ordersError, setOrdersError] = useState<string | null>(null);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [financialSummary, setFinancialSummary] = useState<DesktopFinancialSummary | null>(null);
  const [financeLoading, setFinanceLoading] = useState(false);
  const [financeError, setFinanceError] = useState<string | null>(null);
  const [activities, setActivities] = useState<ActivityItem[]>(INITIAL_ACTIVITIES);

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

  const loadPersistentOrders = useCallback(async () => {
    setOrdersLoading(true);
    setOrdersError(null);
    try {
      const [apiOrders, apiCustomers, apiMaterials] = await Promise.all([
        listOrders(), listCustomers(), listMaterials(),
      ]);
      setPersistentMaterials(apiMaterials);
      setPersistentOrderRecords(apiOrders);
      setPersistentOrders(apiOrders.map(mapDesktopOrder));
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
      const [apiOrders, apiCustomers, outflows, summary] = await Promise.all([
        listOrders(), listCustomers(), listCashOutflows(), getFinancialSummary(),
      ]);
      const paymentGroups = await Promise.all(apiOrders.map((order) => listOrderPayments(order.id)));
      const orderById = new Map(apiOrders.map((order) => [order.id, order]));
      const incoming = paymentGroups.flat().map((payment): Transaction => {
        const order = payment.order_id ? orderById.get(payment.order_id) : undefined;
        return {
          id: payment.id,
          date: payment.paid_at.slice(0, 10),
          type: 'income',
          amount: toTomanFromRial(payment.amount_rial),
          title: payment.note?.trim() || `دریافت سفارش ${order?.order_number ?? ''}`.trim(),
          description: payment.note ?? undefined,
          paymentType: 'partial',
          customerId: order?.customer_id ?? undefined,
          orderId: payment.order_id ?? undefined,
        };
      });
      const outgoing = outflows.map((payment): Transaction => {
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
      setPersistentOrders(apiOrders.map(mapDesktopOrder));
      setPersistentCustomers(apiCustomers.map((customer) => ({
        id: customer.id,
        name: customer.full_name,
        phone: customer.phone ?? '',
        notes: customer.notes ?? undefined,
        createdAt: customer.created_at.slice(0, 10),
      })));
      setTransactions([...incoming, ...outgoing].sort((a, b) => b.date.localeCompare(a.date)));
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
    () => orders.filter((o) => o.status === 'new' || o.status === 'in_progress').length,
    [orders],
  );

  const lowStockCount = useMemo(
    () => materials.filter((m) => m.fullSheets <= m.lowStockThreshold).length,
    [materials],
  );

  const monthlyRevenue = useMemo(
    () => transactions.filter((t) => t.type === 'income').reduce((s, t) => s + t.amount, 0),
    [transactions],
  );

  const monthlyExpenses = useMemo(
    () => transactions.filter((t) => t.type === 'expense').reduce((s, t) => s + t.amount, 0),
    [transactions],
  );

  // Handlers: Machines
  const handleSaveMachine = (payload: Omit<Machine, 'id'> & { id?: string }) => {
    setMachines((prev) => {
      let next: Machine[];
      if (payload.id) {
        next = prev.map((m) =>
          m.id === payload.id ? { ...payload, id: payload.id } : m,
        );
      } else {
        next = [...prev, { ...payload, id: createId('m') }];
      }
      if (payload.isDefault) {
        const targetId = payload.id ?? next[next.length - 1].id;
        next = next.map((m) => ({ ...m, isDefault: m.id === targetId }));
      }
      return next;
    });
    notify(payload.id ? 'پروفایل دستگاه به‌روزرسانی شد.' : 'دستگاه جدید با موفقیت ثبت شد.');
  };

  const handleSetDefaultMachine = (machineId: string) => {
    setMachines((prev) => prev.map((m) => ({ ...m, isDefault: m.id === machineId })));
    notify('دستگاه پیش‌فرض برای محاسبات DXF تغییر کرد.');
  };

  const handleDeleteMachine = (machineId: string) => {
    setMachines((prev) => {
      const remaining = prev.filter((m) => m.id !== machineId);
      if (remaining.length > 0 && !remaining.some((m) => m.isDefault)) {
        remaining[0] = { ...remaining[0], isDefault: true };
      }
      return remaining;
    });
    notify('دستگاه از فهرست حذف شد.', 'info');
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
      notify(error instanceof Error ? error.message : 'بایگانی مشتری ناموفق بود.', 'info');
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
      if (payload.status === 'delivered') {
        throw new Error('وضعیت «تحویل شده» هنوز در گردش‌کار backend پشتیبانی نمی‌شود.');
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
    if (target === 'delivered') {
      throw new Error('وضعیت «تحویل شده» هنوز در گردش‌کار backend پشتیبانی نمی‌شود.');
    }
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

  const handleDeleteOrder = (_orderId: string) => {
    notify('حذف سفارش تا زمان اضافه‌شدن API امن حذف، غیرفعال است.', 'info');
  };

  // Finance entries are immutable ledger records stored in SQLite.
  const handleAddTransaction = async (tx: Omit<Transaction, 'id'>) => {
    try {
      const paidAt = `${tx.date}T12:00:00Z`;
      const note = [tx.title, tx.description].filter(Boolean).join(' — ');
      if (tx.type === 'income') {
        if (!tx.orderId) throw new Error('برای ثبت دریافتی، ابتدا سفارش مرتبط را انتخاب کنید.');
        await recordOrderPayment({
          orderId: tx.orderId,
          amountToman: tx.amount,
          note,
          paidAt,
          paymentMethod: 'cash',
        });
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

  const handleDeleteTransaction = (_txId: string) => {
    notify('سوابق مالی دفتر کل مستقیماً حذف نمی‌شوند؛ اصلاح آن‌ها باید با ثبت سند معکوس انجام شود.', 'info');
  };

  return (
    <div className="min-h-screen flex
    setTransactions((prev) => [{ ...tx, id: createId('tr') }, ...prev]);

    if (tx.type === 'income' && tx.orderId) {
      setOrders((prev) =>
        prev.map((o) =>
          o.id === tx.orderId
            ? { ...o, paidAmount: Math.min(o.totalAmount, o.paidAmount + tx.amount) }
            : o,
        ),
      );
    }

    notify(tx.type === 'income' ? 'درآمد جدید ثبت شد.' : 'هزینه جدید ثبت شد.');
    pushActivity(
      tx.type === 'income' ? 'ثبت درآمد جدید' : 'ثبت هزینه جدید',
      tx.title,
      'finance',
    );
  };

  const handleDeleteTransaction = (txId: string) => {
    setTransactions((prev) => prev.filter((t) => t.id !== txId));
    notify('تراکنش حذف شد.', 'info');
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

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1440px] w-full mx-auto">
          {activeSection === 'dashboard' && (
            <DashboardView
              orders={orders}
              customers={customers}
              materials={materials}
              monthlyRevenue={monthlyRevenue}
              monthlyProfit={monthlyRevenue - monthlyExpenses}
              activities={activities}
              onNavigate={setActiveSection}
            />
          )}

          {activeSection === 'dxf' && <DxfCalculatorView />}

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
              onDeleteOrder={handleDeleteOrder}
              prefillOrder={orderPrefill}
              onClearPrefill={() => setOrderPrefill(null)}
            />
          )}

          {activeSection === 'machines' && (
            <MachinesView
              machines={machines}
              onSaveMachine={handleSaveMachine}
              onSetDefault={handleSetDefaultMachine}
              onDeleteMachine={handleDeleteMachine}
            />
          )}

          {activeSection === 'customers' && (
            <CustomersView
              customers={persistentCustomers}
              orders={persistentOrders}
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
              onDeleteTransaction={handleDeleteTransaction}
            />
          )}
        </main>
      </div>

      <Toast toast={toast} onDismiss={() => setToast(null)} />
    </div>
  );
}
