import { useMemo, useState } from 'react';
import {
  ArrowDownUp,
  ClipboardList,
  Pencil,
  Plus,
  Search,
  Wallet,
} from 'lucide-react';
import type { Customer, Order, OrderStatus } from '../../types/lasercalc';
import type { DesktopMaterial } from '../../services/desktopApi';
import {
  ORDER_STATUS_META,
  formatPersianDate,
  formatToman,
  getOrderRemaining,
  getTodayIso,
  toPersianDigits,
} from '../../utils/formatters';
import { EmptyState } from '../ui/EmptyState';
import { Modal } from '../ui/Modal';

interface OrdersViewProps {
  orders: Order[];
  customers: Customer[];
  materials: DesktopMaterial[];
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  editableOrderIds?: string[];
  onSaveOrder: (order: Omit<Order, 'id' | 'orderNumber'> & { id?: string }) => void;
  onUpdateStatus: (orderId: string, status: OrderStatus) => void;
  onRecordPayment: (orderId: string, amount: number, note: string) => void;
  onRecordRefund: (orderId: string, amount: number, note: string) => Promise<void>;
  prefillOrder?: {
    description: string;
    totalAmount: number;
    laserServiceCost: number;
  } | null;
  onClearPrefill?: () => void;
}

const STATUS_FILTER_OPTIONS: { value: OrderStatus | 'all'; label: string }[] = [
  { value: 'all', label: 'همه' },
  { value: 'new', label: 'جدید' },
  { value: 'in_progress', label: 'در حال انجام' },
  { value: 'completed', label: 'تکمیل شده' },
  { value: 'cancelled', label: 'لغو شده' },
];

export function OrdersView({
  orders,
  customers,
  materials,
  loading = false,
  error = null,
  onRetry,
  editableOrderIds = [],
  onSaveOrder,
  onUpdateStatus,
  onRecordPayment,
  onRecordRefund,
  prefillOrder,
  onClearPrefill,
}: OrdersViewProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<OrderStatus | 'all'>('all');
  // Oldest-first by default as explicitly required
  const [sortOrder, setSortOrder] = useState<'oldest' | 'newest'>('oldest');

  const [formOpen, setFormOpen] = useState(Boolean(prefillOrder));
  const [editingOrder, setEditingOrder] = useState<Order | null>(null);
  const [refundTarget, setRefundTarget] = useState<Order | null>(null);
  const [refundAmount, setRefundAmount] = useState(0);
  const [refundNote, setRefundNote] = useState('بازپرداخت سفارش');
  const [refundError, setRefundError] = useState('');
  const [refundBusy, setRefundBusy] = useState(false);
  const [paymentTarget, setPaymentTarget] = useState<Order | null>(null);
  const [paymentAmount, setPaymentAmount] = useState<number>(0);
  const [paymentNote, setPaymentNote] = useState<string>('');

  // Order form fields
  const [customerId, setCustomerId] = useState(customers[0]?.id ?? '');
  const [description, setDescription] = useState(prefillOrder?.description ?? '');
  const [date, setDate] = useState(getTodayIso());
  const [totalAmount, setTotalAmount] = useState<number>(prefillOrder?.totalAmount ?? 0);
  const [depositAmount, setDepositAmount] = useState<number>(0);
  const [materialCost, setMaterialCost] = useState<number>(0);
  const [laserServiceCost, setLaserServiceCost] = useState<number>(
    prefillOrder?.laserServiceCost ?? 0,
  );
  const [otherCost, setOtherCost] = useState<number>(0);
  const [materialRequirements, setMaterialRequirements] = useState<Array<{ materialId: string; quantityMilli: number }>>([]);
  const [status, setStatus] = useState<OrderStatus>('new');

  const getCustomerName = (id: string) =>
    customers.find((c) => c.id === id)?.name ?? 'مشتری نامشخص';

  const openNewForm = () => {
    setEditingOrder(null);
    setCustomerId(customers[0]?.id ?? '');
    setDescription('');
    setDate(getTodayIso());
    setTotalAmount(0);
    setDepositAmount(0);
    setMaterialCost(0);
    setLaserServiceCost(0);
    setOtherCost(0);
    setMaterialRequirements([]);
    setStatus('new');
    setFormOpen(true);
  };

  const openEditForm = (order: Order) => {
    setEditingOrder(order);
    setCustomerId(order.customerId);
    setDescription(order.description);
    setDate(order.date);
    setTotalAmount(order.totalAmount);
    setDepositAmount(order.depositAmount);
    setMaterialCost(order.materialCost);
    setLaserServiceCost(order.laserServiceCost);
    setOtherCost(order.otherCost);
    setMaterialRequirements(order.materialRequirements ?? []);
    setStatus(order.status);
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditingOrder(null);
    if (onClearPrefill) onClearPrefill();
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!customerId || !description.trim()) return;

    const paidAmount = editingOrder
      ? Math.max(editingOrder.paidAmount, depositAmount)
      : depositAmount;

    onSaveOrder({
      id: editingOrder?.id,
      customerId,
      description: description.trim(),
      date,
      totalAmount: Math.max(0, totalAmount),
      depositAmount: Math.max(0, depositAmount),
      paidAmount: Math.min(Math.max(0, totalAmount), Math.max(0, paidAmount)),
      materialCost: Math.max(0, materialCost),
      materialRequirements: materialRequirements.filter((item) => item.materialId && item.quantityMilli > 0),
      laserServiceCost: Math.max(0, laserServiceCost),
      otherCost: Math.max(0, otherCost),
      status,
      source: editingOrder?.source ?? 'manual',
    });
    closeForm();
  };

  const handleOpenRefund = (order: Order) => {
    setRefundTarget(order);
    setRefundAmount(order.paidAmount);
    setRefundNote('بازپرداخت سفارش');
    setRefundError('');
  };

  const handleConfirmRefund = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!refundTarget || refundBusy || refundAmount <= 0) return;
    if (refundAmount > refundTarget.paidAmount) {
      setRefundError('مبلغ بازپرداخت نمی‌تواند از مبلغ پرداخت خالص بیشتر باشد.');
      return;
    }
    setRefundBusy(true);
    setRefundError('');
    try {
      await onRecordRefund(refundTarget.id, refundAmount, refundNote || 'بازپرداخت سفارش');
      setRefundTarget(null);
    } catch (cause) {
      setRefundError(cause instanceof Error ? cause.message : 'ثبت بازپرداخت ناموفق بود.');
    } finally {
      setRefundBusy(false);
    }
  };

  const handleOpenPayment = (order: Order) => {
    const remaining = getOrderRemaining(order.totalAmount, order.paidAmount);
    setPaymentTarget(order);
    setPaymentAmount(remaining);
    setPaymentNote(remaining === 0 ? '' : 'پرداخت سفارش');
  };

  const handleConfirmPayment = (e: React.FormEvent) => {
    e.preventDefault();
    if (!paymentTarget || paymentAmount <= 0) return;
    onRecordPayment(paymentTarget.id, paymentAmount, paymentNote || 'پرداخت مشتری');
    setPaymentTarget(null);
  };

  const filteredOrders = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return orders
      .filter((order) => {
        if (statusFilter !== 'all' && order.status !== statusFilter) return false;
        if (!q) return true;
        const customerName = getCustomerName(order.customerId).toLowerCase();
        return (
          order.description.toLowerCase().includes(q) ||
          order.orderNumber.toLowerCase().includes(q) ||
          customerName.includes(q)
        );
      })
      .sort((a, b) =>
        sortOrder === 'oldest' ? a.date.localeCompare(b.date) : b.date.localeCompare(a.date),
      );
  }, [orders, searchQuery, statusFilter, sortOrder, customers]);

  const remainingPreview = getOrderRemaining(totalAmount, editingOrder ? Math.max(editingOrder.paidAmount, depositAmount) : depositAmount);

  return (
    <div className="space-y-5">
      {/* Top Toolbar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={openNewForm}
            data-testid="order-add"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-amber-600 hover:bg-amber-700 text-white transition-colors cursor-pointer whitespace-nowrap shrink-0"
          >
            <Plus className="w-4 h-4" />
            <span>ثبت سفارش جدید</span>
          </button>

        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative flex-1 sm:flex-initial sm:w-64">
            <Search className="w-4 h-4 text-slate-400 absolute start-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="جستجو در مشتری یا شرح سفارش..."
              className="w-full h-9 ps-9 pe-3 rounded-lg border border-slate-200 dark:border-[#2a3240] bg-white dark:bg-[#141820] text-xs sm:text-sm text-slate-900 dark:text-[#edf0f5] placeholder:text-slate-400 dark:placeholder:text-[#6e7a90] focus:outline-none focus:ring-2 focus:ring-amber-500/40"
            />
          </div>

          <button
            type="button"
            onClick={() => setSortOrder((s) => (s === 'oldest' ? 'newest' : 'oldest'))}
            className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-slate-200 dark:border-[#2a3240] bg-white dark:bg-[#141820] text-xs font-medium text-slate-700 dark:text-[#c5cede] hover:bg-slate-50 dark:hover:bg-[#1c2330] transition-colors cursor-pointer whitespace-nowrap shrink-0"
          >
            <ArrowDownUp className="w-3.5 h-3.5" />
            <span>{sortOrder === 'oldest' ? 'قدیمی‌ترین ابتدا' : 'جدیدترین ابتدا'}</span>
          </button>
        </div>
      </div>

      {/* Status Filter Tabs */}
      <div className="flex items-center gap-1 p-1 rounded-lg bg-slate-200/70 dark:bg-[#11151c] border border-slate-200 dark:border-[#222834] overflow-x-auto">
        {STATUS_FILTER_OPTIONS.map((opt) => {
          const active = statusFilter === opt.value;
          const count =
            opt.value === 'all'
              ? orders.length
              : orders.filter((o) => o.status === opt.value).length;
          return (
            <button
              key={opt.value}
              type="button"
              onClick={() => setStatusFilter(opt.value)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer whitespace-nowrap shrink-0 ${
                active
                  ? 'bg-white dark:bg-[#1e2633] text-slate-900 dark:text-white shadow-sm'
                  : 'text-slate-600 dark:text-[#909cb2] hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {opt.label} ({toPersianDigits(count)})
            </button>
          );
        })}
      </div>

      {error && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-300/70 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-200">
          <span>{error}</span>
          {onRetry && (
            <button type="button" onClick={onRetry} className="rounded-md border border-current/30 px-3 py-1.5 text-xs font-medium hover:bg-rose-100 dark:hover:bg-rose-900/30">
              تلاش دوباره
            </button>
          )}
        </div>
      )}

      {loading && (
        <div role="status" className="rounded-lg border border-slate-200 dark:border-[#252c38] px-4 py-3 text-sm text-slate-500 dark:text-[#a5b0c2]">
          در حال دریافت سفارش‌ها از پایگاه داده...
        </div>
      )}

      {/* Orders Table */}
      <div className="rounded-xl border border-slate-200 dark:border-[#252c38] bg-white dark:bg-[#141820] overflow-hidden">
        {loading ? (
          <div className="px-5 py-10 text-center text-sm text-slate-500 dark:text-[#909cb2]">در حال بارگذاری...</div>
        ) : filteredOrders.length === 0 ? (
          <EmptyState
            icon={<ClipboardList className="w-5 h-5" />}
            title="سفارشی مطابق فیلتر پیدا نشد"
            description="فیلتر وضعیت یا عبارت جستجو را تغییر دهید یا یک سفارش جدید ثبت کنید."
            actionLabel="ثبت سفارش جدید"
            onAction={openNewForm}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-start border-collapse min-w-[920px]">
              <thead>
                <tr className="border-b border-slate-200 dark:border-[#252c38] bg-slate-50 dark:bg-[#10141b] text-xs font-medium text-slate-500 dark:text-[#8b96aa]">
                  <th className="py-3 px-4 text-start">کد و تاریخ</th>
                  <th className="py-3 px-4 text-start">مشتری</th>
                  <th className="py-3 px-4 text-start">شرح سفارش</th>
                  <th className="py-3 px-4 text-start">مبلغ کل</th>
                  <th className="py-3 px-4 text-start">هزینه مواد</th>
                  <th className="py-3 px-4 text-start">بیعانه / پرداختی</th>
                  <th className="py-3 px-4 text-start">مانده حساب</th>
                  <th className="py-3 px-4 text-start">وضعیت</th>
                  <th className="py-3 px-4 text-end">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-[#202632]">
                {filteredOrders.map((order) => {
                  const remaining = getOrderRemaining(order.totalAmount, order.paidAmount);
                  const statusMeta = ORDER_STATUS_META[order.status];
                  return (
                    <tr
                      key={order.id}
                      className="hover:bg-slate-50/80 dark:hover:bg-[#181e28] transition-colors"
                    >
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <div className="font-mono text-xs text-slate-700 dark:text-[#cbd3e1]" dir="ltr">
                          {order.orderNumber}
                        </div>
                        <div className="text-xs text-slate-400 dark:text-[#768298] tabular-nums mt-0.5">
                          {formatPersianDate(order.date)}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 font-medium text-slate-900 dark:text-[#edf0f5] whitespace-nowrap">
                        {getCustomerName(order.customerId)}
                      </td>
                      <td className="py-3.5 px-4 max-w-[260px]">
                        <div className="text-slate-700 dark:text-[#cbd3e1] truncate" title={order.description}>
                          {order.description}
                        </div>
                        {order.source === 'denavand' && (
                          <div className="text-[11px] text-sky-600 dark:text-sky-400 mt-0.5">
                            منبع: سایت DENAVAND
                          </div>
                        )}
                      </td>
                      <td className="py-3.5 px-4 tabular-nums font-medium text-slate-900 dark:text-[#edf0f5] whitespace-nowrap">
                        {formatToman(order.totalAmount)}
                      </td>
                      <td className="py-3.5 px-4 tabular-nums text-slate-600 dark:text-[#a5b0c2] whitespace-nowrap">
                        {formatToman(order.materialCost)}
                      </td>
                      <td className="py-3.5 px-4 tabular-nums text-slate-600 dark:text-[#a5b0c2] whitespace-nowrap">
                        {formatToman(order.paidAmount)}
                      </td>
                      <td
                        className={`py-3.5 px-4 tabular-nums font-medium whitespace-nowrap ${
                          remaining > 0
                            ? 'text-amber-600 dark:text-amber-400'
                            : 'text-emerald-600 dark:text-emerald-400'
                        }`}
                      >
                        {remaining > 0 ? formatToman(remaining) : 'تسویه شده'}
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <select
                          aria-label={`تغییر وضعیت سفارش ${order.orderNumber}`}
                          value={order.status}
                          onChange={(e) => onUpdateStatus(order.id, e.target.value as OrderStatus)}
                          className={`h-8 px-2 rounded-md border border-slate-200 dark:border-[#2c3545] bg-transparent text-xs font-medium focus:outline-none focus:ring-2 focus:ring-amber-500/40 cursor-pointer ${statusMeta.colorClass}`}
                        >
                          <option value="new" className="text-slate-900 dark:text-slate-100 bg-white dark:bg-[#141820]">
                            جدید
                          </option>
                          <option value="in_progress" className="text-slate-900 dark:text-slate-100 bg-white dark:bg-[#141820]">
                            در حال انجام
                          </option>
                          <option value="completed" className="text-slate-900 dark:text-slate-100 bg-white dark:bg-[#141820]">
                            تکمیل شده
                          </option>
                          <option value="cancelled" className="text-slate-900 dark:text-slate-100 bg-white dark:bg-[#141820]">
                            لغو شده
                          </option>
                        </select>
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <div className="flex items-center justify-end gap-1">
                          {remaining > 0 && order.status !== 'cancelled' && (
                            <button
                              type="button"
                              onClick={() => handleOpenPayment(order)}
                              className="p-1.5 rounded-md text-slate-500 hover:text-emerald-600 hover:bg-emerald-500/10 dark:text-[#8b96aa] dark:hover:text-emerald-400 transition-colors cursor-pointer"
                              title="ثبت پرداخت یا تسویه"
                              aria-label="ثبت پرداخت یا تسویه"
                            >
                              <Wallet className="w-4 h-4" />
                            </button>
                          )}
                          {order.paidAmount > 0 && (
                            <button
                              type="button"
                              onClick={() => handleOpenRefund(order)}
                              className="p-1.5 rounded-md text-slate-500 hover:text-rose-600 hover:bg-rose-500/10 dark:text-[#8b96aa] dark:hover:text-rose-400 transition-colors cursor-pointer"
                              title="ثبت بازپرداخت"
                              aria-label="ثبت بازپرداخت"
                            >
                              <ArrowDownUp className="w-4 h-4" />
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => openEditForm(order)}
                            disabled={!editableOrderIds.includes(order.id)}
                            className={`p-1.5 rounded-md transition-colors ${editableOrderIds.includes(order.id)
                              ? 'text-slate-500 hover:text-slate-900 hover:bg-slate-100 dark:text-[#8b96aa] dark:hover:text-white dark:hover:bg-[#232b38] cursor-pointer'
                              : 'text-slate-300 dark:text-[#566174] cursor-not-allowed'}`}
                            title={editableOrderIds.includes(order.id)
                              ? 'ویرایش سفارش پیش‌نویس'
                              : 'فقط سفارش پیش‌نویس بدون پرداخت قابل ویرایش است'}
                            aria-label={editableOrderIds.includes(order.id)
                              ? 'ویرایش سفارش'
                              : 'ویرایش سفارش (غیرفعال)'}
                          >
                            <Pencil className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add / Edit Order Modal */}
      <Modal
        open={formOpen}
        onClose={closeForm}
        title={editingOrder ? `ویرایش سفارش ${editingOrder.orderNumber}` : 'ثبت سفارش جدید'}
        maxWidthClass="max-w-xl"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
                مشتری
              </label>
              <select
                required
                value={customerId}
                data-testid="order-customer"
                onChange={(e) => setCustomerId(e.target.value)}
                className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm text-slate-900 dark:text-[#edf0f5]"
              >
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.phone})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
                تاریخ سفارش
              </label>
              <input
                type="date"
                disabled
                value={date}
                onChange={(e) => setDate(e.target.value)}
                dir="ltr"
                className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-100 dark:bg-[#171d27] text-sm font-mono text-slate-500 dark:text-[#8994a8] cursor-not-allowed"
              />
              <p className="mt-1 text-[10px] text-slate-400">تاریخ ثبت را پایگاه داده به‌صورت خودکار تعیین می‌کند.</p>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
              شرح سفارش
            </label>
            <textarea
              required
              rows={2}
              value={description}
              data-testid="order-description"
              onChange={(e) => setDescription(e.target.value)}
              placeholder="مثلاً: برش ۱۰ عدد جعبه هدیه MDF ۳ میل"
              className="w-full p-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm text-slate-900 dark:text-[#edf0f5]"
            />
          </div>

          <section className="space-y-3 rounded-xl border border-slate-200 dark:border-[#252c38] p-3.5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-800 dark:text-[#e6eaf1]">مواد اولیه سفارش</h3>
                <p className="mt-1 text-[11px] text-slate-500 dark:text-[#8994a8]">مصرف مواد و هزینه آن هنگام ثبت، در پایگاه داده ذخیره می‌شود.</p>
              </div>
              <button
                type="button"
                disabled={materials.length === 0 || materialRequirements.length >= materials.length}
                onClick={() => {
                  const available = materials.find((material) => !materialRequirements.some((line) => line.materialId === material.id));
                  if (available) setMaterialRequirements((current) => [...current, { materialId: available.id, quantityMilli: 1000 }]);
                }}
                className="rounded-lg border border-amber-500/40 px-3 py-2 text-xs font-medium text-amber-700 dark:text-amber-300 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                افزودن متریال
              </button>
            </div>
            {materials.length === 0 ? (
              <p className="rounded-lg bg-slate-50 dark:bg-[#0f131a] px-3 py-3 text-xs text-slate-500 dark:text-[#9aa5b8]">
                متریال فعالی در انبار ثبت نشده است. ابتدا از بخش انبار متریال و قیمت خرید آن را ثبت کنید.
              </p>
            ) : materialRequirements.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-[#8994a8]">برای محاسبه بهای تمام‌شده، مواد مصرفی این سفارش را اضافه کنید.</p>
            ) : (
              <div className="space-y-2.5">
                {materialRequirements.map((line, index) => {
                  const selected = materials.find((material) => material.id === line.materialId);
                  const estimatedCostToman = selected
                    ? Math.round((line.quantityMilli * selected.default_unit_cost_rial) / 10000)
                    : 0;
                  const availableMilli = selected?.stock_quantity_milli ?? 0;
                  return (
                    <div key={index} className="grid grid-cols-1 sm:grid-cols-[minmax(0,1fr)_112px_auto] gap-2 items-end">
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-500 dark:text-[#8994a8]">متریال</label>
                        <select
                          required
                          value={line.materialId}
                          onChange={(event) => setMaterialRequirements((current) => current.map((item, i) => i === index ? { ...item, materialId: event.target.value } : item))}
                          className="h-10 w-full rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] px-2 text-xs text-slate-900 dark:text-[#edf0f5]"
                        >
                          <option value="" disabled>انتخاب متریال</option>
                          {materials.filter((material) => material.id === line.materialId || !materialRequirements.some((other, i) => i !== index && other.materialId === material.id)).map((material) => (
                            <option key={material.id} value={material.id}>{material.name} · {material.stock_unit}</option>
                          ))}
                        </select>
                        {selected && (
                          <div className="mt-1 space-y-0.5 text-[10px]">
                            <p className="text-slate-500 dark:text-[#8994a8]">موجودی: {(availableMilli / 1000).toLocaleString('fa-IR')} {selected.stock_unit} · هزینه تقریبی: {formatToman(estimatedCostToman)}</p>
                            {line.quantityMilli > availableMilli && (
                              <p className="text-amber-700 dark:text-amber-300">موجودی فعلی کافی نیست؛ تکمیل سفارش تا تأمین موجودی ممکن نخواهد بود.</p>
                            )}
                          </div>
                        )}
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-500 dark:text-[#8994a8]">مقدار ({selected?.stock_unit ?? 'واحد'})</label>
                        <input
                          required
                          type="number"
                          min="0.001"
                          step="0.001"
                          value={line.quantityMilli / 1000}
                          onChange={(event) => {
                            const quantityMilli = Math.round((Number(event.target.value) || 0) * 1000);
                            setMaterialRequirements((current) => current.map((item, i) => i === index ? { ...item, quantityMilli } : item));
                          }}
                          dir="ltr"
                          className="h-10 w-full rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] px-2 text-sm font-mono text-slate-900 dark:text-[#edf0f5]"
                        />
                      </div>
                      <button
                        type="button"
                        onClick={() => setMaterialRequirements((current) => current.filter((_, i) => i !== index))}
                        className="h-10 rounded-lg border border-rose-300/60 px-3 text-xs text-rose-600 dark:border-rose-900/50 dark:text-rose-300"
                        aria-label="حذف متریال از سفارش"
                      >
                        حذف
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          <section className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 rounded-xl border border-slate-200 dark:border-[#252c38] p-3.5">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
                هزینه خدمات برش و حکاکی (تومان)
              </label>
              <input
                type="number"
                min={0}
                step={1000}
                value={laserServiceCost}
                data-testid="order-laser-cost"
                onChange={(event) => setLaserServiceCost(Math.max(0, Number(event.target.value) || 0))}
                dir="ltr"
                className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm font-mono tabular-nums text-slate-900 dark:text-[#edf0f5]"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
                سایر هزینه‌های مستقیم سفارش (تومان)
              </label>
              <input
                type="number"
                min={0}
                step={1000}
                value={otherCost}
                data-testid="order-other-cost"
                onChange={(event) => setOtherCost(Math.max(0, Number(event.target.value) || 0))}
                dir="ltr"
                className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm font-mono tabular-nums text-slate-900 dark:text-[#edf0f5]"
              />
            </div>
          </section>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
                مبلغ کل (تومان)
              </label>
              <input
                type="number"
                min={0}
                step={10000}
                value={totalAmount}
                data-testid="order-total"
                onChange={(e) => setTotalAmount(Number(e.target.value) || 0)}
                dir="ltr"
                className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm font-mono tabular-nums text-slate-900 dark:text-[#edf0f5]"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
                بیعانه دریافتی (تومان)
              </label>
              <input
                type="number"
                min={0}
                step={10000}
                value={depositAmount}
                onChange={(e) => setDepositAmount(Number(e.target.value) || 0)}
                dir="ltr"
                className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm font-mono tabular-nums text-slate-900 dark:text-[#edf0f5]"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
                وضعیت سفارش
              </label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as OrderStatus)}
                className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm text-slate-900 dark:text-[#edf0f5]"
              >
                <option value="new">جدید</option>
                <option value="in_progress">در حال انجام</option>
                <option value="completed">تکمیل شده</option>
                <option value="cancelled">لغو شده</option>
              </select>
            </div>
          </div>

          <div className="px-3.5 py-2.5 rounded-lg bg-slate-50 dark:bg-[#0f131a] border border-slate-200 dark:border-[#222834] flex items-center justify-between text-xs">
            <span className="text-slate-500 dark:text-[#8b96aa]">مانده حساب مشتری:</span>
            <span className="font-semibold tabular-nums text-amber-600 dark:text-amber-400">
              {formatToman(remainingPreview)}
            </span>
          </div>

          <p className="rounded-lg border border-slate-200 dark:border-[#252c38] px-3.5 py-2.5 text-xs leading-6 text-slate-500 dark:text-[#909cb2]">
            هزینه مواد بر اساس قیمت ثبت‌شده در انبار محاسبه و به‌صورت snapshot در سفارش نگهداری می‌شود. موجودی هنگام تکمیل سفارش کنترل و مصرف می‌شود.
          </p>

          <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-slate-200 dark:border-[#252c38]">
            <button
              type="button"
              onClick={closeForm}
              className="px-4 py-2 rounded-lg text-sm font-medium border border-slate-200 dark:border-[#2d3646] text-slate-700 dark:text-[#cbd3e1] hover:bg-slate-100 dark:hover:bg-[#1e2532] cursor-pointer"
            >
              انصراف
            </button>
            <button
              type="submit"
              className="px-5 py-2 rounded-lg text-sm font-medium bg-amber-600 hover:bg-amber-700 text-white cursor-pointer"
            >
              {editingOrder ? 'ذخیره تغییرات' : 'ثبت سفارش'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Record Payment Modal */}
      <Modal
        open={Boolean(paymentTarget)}
        onClose={() => setPaymentTarget(null)}
        title="ثبت پرداخت سفارش"
        description={
          paymentTarget
            ? `${paymentTarget.orderNumber} — مانده فعلی: ${formatToman(getOrderRemaining(paymentTarget.totalAmount, paymentTarget.paidAmount))}`
            : undefined
        }
        maxWidthClass="max-w-md"
      >
        <form onSubmit={handleConfirmPayment} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
              مبلغ دریافتی (تومان)
            </label>
            <input
              type="number"
              min={1000}
              value={paymentAmount}
              data-testid="order-payment-amount"
              onChange={(e) => setPaymentAmount(Number(e.target.value) || 0)}
              dir="ltr"
              className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm font-mono tabular-nums text-slate-900 dark:text-[#edf0f5]"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede] mb-1.5">
              توضیح پرداخت
            </label>
            <input
              type="text"
              value={paymentNote}
              onChange={(e) => setPaymentNote(e.target.value)}
              placeholder="مثلاً: تسویه نهایی کارت‌به‌کارت"
              className="w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] text-sm text-slate-900 dark:text-[#edf0f5]"
            />
          </div>
          <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-slate-200 dark:border-[#252c38]">
            <button
              type="button"
              onClick={() => setPaymentTarget(null)}
              className="px-4 py-2 rounded-lg text-sm font-medium border border-slate-200 dark:border-[#2d3646] text-slate-700 dark:text-[#cbd3e1] cursor-pointer"
            >
              انصراف
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg text-sm font-medium bg-emerald-600 hover:bg-emerald-700 text-white cursor-pointer"
            >
              ثبت پرداخت
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(refundTarget)}
        onClose={() => !refundBusy && setRefundTarget(null)}
        title="ثبت بازپرداخت سفارش"
        description={refundTarget ? `${refundTarget.orderNumber} — مبلغ قابل بازپرداخت: ${formatToman(refundTarget.paidAmount)}` : undefined}
        maxWidthClass="max-w-md"
      >
        <form onSubmit={handleConfirmRefund} className="space-y-4">
          {refundError && <p role="alert" className="text-sm text-rose-500">{refundError}</p>}
          <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede]">
            مبلغ بازپرداخت (تومان)
            <input
              type="number"
              min={1000}
              max={refundTarget?.paidAmount ?? 0}
              value={refundAmount}
              onChange={(event) => setRefundAmount(Number(event.target.value) || 0)}
              data-testid="order-refund-amount"
              dir="ltr"
              className="mt-1 h-10 w-full rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] px-3 text-sm font-mono tabular-nums text-slate-900 dark:text-[#edf0f5]"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700 dark:text-[#c5cede]">
            توضیح بازپرداخت
            <input
              value={refundNote}
              onChange={(event) => setRefundNote(event.target.value)}
              className="mt-1 h-10 w-full rounded-lg border border-slate-200 dark:border-[#2b3342] bg-slate-50 dark:bg-[#0f131a] px-3 text-sm text-slate-900 dark:text-[#edf0f5]"
            />
          </label>
          <div className="flex justify-end gap-2 border-t border-slate-200 pt-3 dark:border-[#252c38]">
            <button type="button" disabled={refundBusy} onClick={() => setRefundTarget(null)} className="rounded-lg border border-slate-200 px-4 py-2 text-sm dark:border-[#2d3646]">انصراف</button>
            <button type="submit" disabled={refundBusy || refundAmount <= 0} className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{refundBusy ? 'در حال ثبت…' : 'ثبت بازپرداخت'}</button>
          </div>
        </form>
      </Modal>

    </div>
  );
}
