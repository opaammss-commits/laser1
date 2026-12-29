import { useMemo, useState } from 'react';
import { Archive, Package, Pencil, Plus, Search } from 'lucide-react';
import type { DesktopMaterial, DesktopProduct, SaveDesktopProductInput } from '../../services/desktopApi';
import { toTomanFromRial } from '../../services/desktopApi';
import { formatToman, toPersianDigits } from '../../utils/formatters';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { EmptyState } from '../ui/EmptyState';
import { Modal } from '../ui/Modal';

interface Props {
  products: DesktopProduct[];
  materials: DesktopMaterial[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onSaveProduct: (input: SaveDesktopProductInput) => Promise<void>;
  onArchiveProduct: (id: string) => Promise<void>;
}
const field = 'w-full h-10 px-3 rounded-lg border border-slate-200 dark:border-[#2b3342] bg-white dark:bg-[#0f131a] text-sm text-slate-900 dark:text-[#edf0f5]';

export function ProductsView({ products, materials, loading, error, onRetry, onSaveProduct, onArchiveProduct }: Props) {
  const [query, setQuery] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<DesktopProduct | null>(null);
  const [archiveTarget, setArchiveTarget] = useState<DesktopProduct | null>(null);
  const [name, setName] = useState('');
  const [sku, setSku] = useState('');
  const [description, setDescription] = useState('');
  const [materialId, setMaterialId] = useState('');
  const [materialQuantity, setMaterialQuantity] = useState('1000');
  const [price, setPrice] = useState('');
  const [specifications, setSpecifications] = useState('{}');
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState('');
  const rows = useMemo(() => {
    const term = query.trim().toLocaleLowerCase();
    return products.filter((p) => !term || p.name.toLocaleLowerCase().includes(term) || (p.sku ?? '').toLocaleLowerCase().includes(term));
  }, [products, query]);

  const openNew = () => {
    setEditing(null); setName(''); setSku(''); setDescription(''); setMaterialId('');
    setMaterialQuantity('1000'); setPrice(''); setSpecifications('{}'); setFormError(''); setFormOpen(true);
  };
  const openEdit = (p: DesktopProduct) => {
    setEditing(p); setName(p.name); setSku(p.sku ?? ''); setDescription(p.description ?? '');
    setMaterialId(p.material_id ?? ''); setMaterialQuantity(String(p.material_quantity_milli ?? 1000));
    setPrice(p.base_price_rial === null ? '' : String(toTomanFromRial(p.base_price_rial)));
    setSpecifications(p.specifications_json || '{}'); setFormError(''); setFormOpen(true);
  };
  const save = async (event: React.FormEvent) => {
    event.preventDefault(); if (busy) return;
    const qty = materialQuantity.trim() ? Number(materialQuantity) : undefined;
    const basePrice = price.trim() ? Number(price) : undefined;
    if (qty !== undefined && (!Number.isSafeInteger(qty) || qty < 0)) { setFormError('مقدار مصرف متریال نامعتبر است.'); return; }
    if (basePrice !== undefined && (!Number.isSafeInteger(basePrice) || basePrice < 0)) { setFormError('قیمت پایه نامعتبر است.'); return; }
    setBusy(true); setFormError('');
    try {
      await onSaveProduct({ id: editing?.id, name, sku, description, materialId, materialQuantityMilli: materialId ? qty : undefined, basePriceToman: basePrice, specificationsJson: specifications });
      setFormOpen(false);
    } catch (cause) { setFormError(cause instanceof Error ? cause.message : 'ذخیره محصول ناموفق بود.'); }
    finally { setBusy(false); }
  };
  const archive = async () => {
    if (!archiveTarget || busy) return;
    setBusy(true);
    try { await onArchiveProduct(archiveTarget.id); setArchiveTarget(null); }
    catch (cause) { setFormError(cause instanceof Error ? cause.message : 'بایگانی محصول ناموفق بود.'); }
    finally { setBusy(false); }
  };

  return <div className="space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h2 className="text-base font-semibold text-slate-900 dark:text-[#edf0f5]">کاتالوگ محصولات</h2><p className="mt-1 text-xs text-slate-500 dark:text-[#8b96aa]">محصولات، مشخصات، متریال مصرفی و قیمت پایه در SQLite ذخیره می‌شوند.</p></div>
      <button type="button" data-testid="product-add" onClick={openNew} className="inline-flex items-center gap-2 rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-700"><Plus className="h-4 w-4"/>افزودن محصول</button>
    </div>
    {error && <div role="alert" className="rounded-lg border border-rose-300/60 bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-300">{error} <button type="button" onClick={onRetry} className="ms-2 underline">تلاش دوباره</button></div>}
    {formError && !formOpen && <p role="alert" className="text-sm text-rose-500">{formError}</p>}
    <div className="relative max-w-sm"><Search className="absolute start-3 top-3 h-4 w-4 text-slate-400"/><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="جستجو در نام یا کد محصول..." className={field+' ps-9'}/></div>
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-[#252c38] dark:bg-[#141820]">
      {loading ? <div role="status" className="p-10 text-center text-sm text-slate-500">در حال بارگذاری محصولات از SQLite...</div> : rows.length === 0 ? <EmptyState icon={<Package className="h-5 w-5"/>} title="محصولی ثبت نشده است" description="برای شروع، اولین محصول کارگاه را اضافه کنید." actionLabel="افزودن محصول" onAction={openNew}/> : <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-sm">
        <thead><tr className="bg-slate-50 text-xs text-slate-500 dark:bg-[#10141b]"><th className="p-3 text-start">محصول</th><th className="p-3 text-start">کد</th><th className="p-3 text-start">متریال</th><th className="p-3 text-start">قیمت پایه</th><th className="p-3 text-end">عملیات</th></tr></thead>
        <tbody>{rows.map((p) => <tr key={p.id} data-testid={`product-row-${p.id}`} className="border-t border-slate-100 dark:border-[#252c38]"><td className="p-3"><div className="font-medium">{p.name}</div>{p.description && <div className="mt-1 max-w-xs truncate text-xs text-slate-500">{p.description}</div>}</td><td className="p-3 font-mono text-xs" dir="ltr">{p.sku || '—'}</td><td className="p-3 text-xs text-slate-500">{materials.find((m) => m.id === p.material_id)?.name ?? 'بدون متریال'}</td><td className="p-3 tabular-nums">{p.base_price_rial === null ? 'تعیین نشده' : formatToman(toTomanFromRial(p.base_price_rial))}</td><td className="p-3"><div className="flex justify-end gap-1"><button type="button" onClick={() => openEdit(p)} aria-label="ویرایش محصول" className="rounded-md p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-[#232b38]"><Pencil className="h-4 w-4"/></button><button type="button" onClick={() => setArchiveTarget(p)} aria-label="بایگانی محصول" className="rounded-md p-2 text-slate-500 hover:bg-rose-500/10 hover:text-rose-500"><Archive className="h-4 w-4"/></button></div></td></tr>)}</tbody>
      </table></div>}
    </div>
    <div className="text-xs text-slate-500">{toPersianDigits(products.length)} محصول فعال</div>
    <Modal open={formOpen} onClose={() => !busy && setFormOpen(false)} title={editing ? 'ویرایش محصول' : 'افزودن محصول'} maxWidthClass="max-w-2xl">
      <form onSubmit={save} className="space-y-4">
        {formError && <p role="alert" className="text-sm text-rose-500">{formError}</p>}
        <div className="grid gap-3 sm:grid-cols-2"><label className="text-xs text-slate-500">نام محصول<input required data-testid="product-name" value={name} onChange={(e) => setName(e.target.value)} className={field+' mt-1'}/></label><label className="text-xs text-slate-500">کد محصول<input data-testid="product-sku" value={sku} onChange={(e) => setSku(e.target.value)} className={field+' mt-1'} dir="ltr"/></label></div>
        <label className="block text-xs text-slate-500">شرح<input value={description} onChange={(e) => setDescription(e.target.value)} className={field+' mt-1'}/></label>
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="text-xs text-slate-500">متریال مرتبط<select value={materialId} onChange={(e) => setMaterialId(e.target.value)} className={field+' mt-1'}><option value="">بدون متریال</option>{materials.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
          <label className="text-xs text-slate-500">مصرف متریال (هزارم واحد)<input type="number" min="0" value={materialQuantity} onChange={(e) => setMaterialQuantity(e.target.value)} className={field+' mt-1'}/></label>
          <label className="text-xs text-slate-500">قیمت پایه (تومان)<input type="number" min="0" value={price} onChange={(e) => setPrice(e.target.value)} className={field+' mt-1'}/></label>
        </div>
        <label className="block text-xs text-slate-500">مشخصات فنی (JSON)<textarea rows={4} value={specifications} onChange={(e) => setSpecifications(e.target.value)} className={field+' mt-1 h-auto py-2 font-mono text-xs'} dir="ltr"/></label>
        <div className="flex justify-end gap-2 border-t border-slate-200 pt-3 dark:border-[#252c38]"><button type="button" disabled={busy} onClick={() => setFormOpen(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-sm dark:border-[#2b3342]">انصراف</button><button type="submit" disabled={busy} data-testid="product-save" className="rounded-lg bg-amber-600 px-5 py-2 text-sm font-medium text-white disabled:opacity-60">{busy ? 'در حال ذخیره…' : 'ذخیره محصول'}</button></div>
      </form>
    </Modal>
    <ConfirmDialog open={Boolean(archiveTarget)} onClose={() => setArchiveTarget(null)} onConfirm={() => void archive()} title="بایگانی محصول" message={archiveTarget ? `آیا محصول «${archiveTarget.name}» بایگانی شود؟` : ''}/>
  </div>;
}
