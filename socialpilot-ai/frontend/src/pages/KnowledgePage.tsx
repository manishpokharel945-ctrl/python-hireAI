import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookOpen,
  CheckCircle2,
  Eye,
  FileText,
  FlaskConical,
  Package,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission } from '@/hooks/usePermission';
import { api } from '@/services/api';
import type {
  ApiError,
  BusinessPolicyItem,
  KnowledgeDocumentItem,
  KnowledgeTestResponse,
  ProductCSVPreviewResponse,
  ProductItem,
} from '@/types';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import Drawer from '@/components/ui/Drawer';
import EmptyState from '@/components/ui/EmptyState';
import Input from '@/components/ui/Input';
import Modal from '@/components/ui/Modal';
import PageHeader from '@/components/ui/PageHeader';
import Select from '@/components/ui/Select';
import Spinner from '@/components/ui/Spinner';
import Tabs from '@/components/ui/Tabs';
import Textarea from '@/components/ui/Textarea';

const STATUS_BADGE: Record<string, 'success' | 'warning' | 'error' | 'default'> = {
  ready: 'success',
  processing: 'warning',
  pending: 'default',
  failed: 'error',
};

export default function KnowledgePage() {
  const { activeBusiness } = useAuth();
  const queryClient = useQueryClient();
  const canManageKB = usePermission('knowledge.manage');
  const canViewProducts = usePermission('products.view');
  const canManageProducts = usePermission('products.manage');

  const [tab, setTab] = useState('documents');
  const [docSearch, setDocSearch] = useState('');
  const [prodSearch, setProdSearch] = useState('');
  const [dragOver, setDragOver] = useState(false);

  // Modals & Drawers
  const [textModalOpen, setTextModalOpen] = useState(false);
  const [textTitle, setTextTitle] = useState('');
  const [textSourceType, setTextSourceType] = useState<'text' | 'faq' | 'manual'>('text');
  const [textContent, setTextContent] = useState('');
  const [previewDocId, setPreviewDocId] = useState<string | null>(null);

  const [productModalOpen, setProductModalOpen] = useState(false);
  const [editingProduct, setEditingProduct] = useState<ProductItem | null>(null);
  const [prodForm, setProdForm] = useState({
    name: '',
    description: '',
    category: '',
    sku: '',
    price: '',
    currency: activeBusiness?.currency || 'NPR',
    availability_status: 'in_stock' as ProductItem['availability_status'],
    stock_quantity: '',
  });

  // CSV Import Wizard
  const [csvModalOpen, setCsvModalOpen] = useState(false);
  const [csvRaw, setCsvRaw] = useState('');
  const [csvPreview, setCsvPreview] = useState<ProductCSVPreviewResponse | null>(null);
  const [csvMapping, setCsvMapping] = useState<Record<string, string | null>>({});

  // Policies form state
  const [policyForm, setPolicyForm] = useState({
    delivery_policy: '',
    kathmandu_charge: '',
    outside_valley_charge: '',
    return_policy: '',
    payment_methods_text: 'eSewa, Khalti, Cash on Delivery',
    contact_phone: '',
    contact_email: '',
    store_address: '',
    holiday_dates: '',
    discount_notes: '',
  });

  // Test Knowledge
  const [testQuery, setTestQuery] = useState('');
  const [testResult, setTestResult] = useState<KnowledgeTestResponse | null>(null);

  // Queries
  const docsQuery = useQuery({
    queryKey: ['kb-documents', activeBusiness?.id, docSearch],
    queryFn: () =>
      api.get<{ items: KnowledgeDocumentItem[]; total: number }>(
        `/knowledge/documents${docSearch.trim() ? `?q=${encodeURIComponent(docSearch.trim())}` : ''}`
      ),
    enabled: !!activeBusiness,
  });

  const previewDocQuery = useQuery({
    queryKey: ['kb-document-detail', previewDocId],
    queryFn: () => api.get<KnowledgeDocumentItem>(`/knowledge/documents/${previewDocId}`),
    enabled: !!previewDocId,
  });

  const productsQuery = useQuery({
    queryKey: ['products', activeBusiness?.id, prodSearch],
    queryFn: () =>
      api.get<{ items: ProductItem[]; total: number }>(
        `/products${prodSearch.trim() ? `?q=${encodeURIComponent(prodSearch.trim())}` : ''}`
      ),
    enabled: !!activeBusiness && canViewProducts,
  });

  const policyQuery = useQuery({
    queryKey: ['kb-policies', activeBusiness?.id],
    queryFn: async () => {
      const p = await api.get<BusinessPolicyItem>('/knowledge/policies');
      const dc = (p.delivery_charges || {}) as Record<string, unknown>;
      const ci = (p.contact_info || {}) as Record<string, unknown>;
      const dr = (p.discount_rules || {}) as Record<string, unknown>;
      const pm = Array.isArray(p.payment_methods) ? p.payment_methods.join(', ') : '';
      const hol = Array.isArray(p.hours_exceptions)
        ? p.hours_exceptions.map((h) => String((h as Record<string, unknown>).date || h)).join(', ')
        : '';
      setPolicyForm({
        delivery_policy: p.delivery_policy || '',
        kathmandu_charge: dc.kathmandu_valley !== undefined ? String(dc.kathmandu_valley) : '',
        outside_valley_charge: dc.outside_valley !== undefined ? String(dc.outside_valley) : '',
        return_policy: p.return_policy || '',
        payment_methods_text: pm || 'eSewa, Khalti, Cash on Delivery',
        contact_phone: String(ci.phone || ''),
        contact_email: String(ci.email || ''),
        store_address: String(ci.address || ''),
        holiday_dates: hol,
        discount_notes: String(dr.summary || ''),
      });
      return p;
    },
    enabled: !!activeBusiness,
  });

  // Mutations
  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('title', file.name);
      return api.upload<KnowledgeDocumentItem>('/knowledge/documents', fd);
    },
    onSuccess: () => {
      toast.success('Document uploaded and queued for indexing.');
      void queryClient.invalidateQueries({ queryKey: ['kb-documents'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Upload failed'),
  });

  const addTextMutation = useMutation({
    mutationFn: () =>
      api.post<KnowledgeDocumentItem>('/knowledge/documents/text', {
        title: textTitle.trim(),
        source_type: textSourceType,
        content: textContent.trim(),
      }),
    onSuccess: () => {
      toast.success('Knowledge entry saved and indexed.');
      setTextModalOpen(false);
      setTextTitle('');
      setTextContent('');
      void queryClient.invalidateQueries({ queryKey: ['kb-documents'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to save entry'),
  });

  const deleteDocMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/knowledge/documents/${id}`),
    onSuccess: () => {
      toast.success('Document deleted.');
      void queryClient.invalidateQueries({ queryKey: ['kb-documents'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Delete failed'),
  });

  const reembedMutation = useMutation({
    mutationFn: () => api.post<{ queued_documents: number }>('/knowledge/documents/re-embed'),
    onSuccess: (res) => {
      toast.success(`Re-queued ${res.queued_documents} document(s) for embedding.`);
      void queryClient.invalidateQueries({ queryKey: ['kb-documents'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Re-embed failed'),
  });

  const saveProductMutation = useMutation({
    mutationFn: () => {
      const payload = {
        name: prodForm.name.trim(),
        description: prodForm.description.trim() || null,
        category: prodForm.category.trim() || null,
        sku: prodForm.sku.trim() || null,
        price: prodForm.price ? Number(prodForm.price) : null,
        currency: prodForm.currency || 'NPR',
        availability_status: prodForm.availability_status,
        stock_quantity: prodForm.stock_quantity ? Number(prodForm.stock_quantity) : null,
      };
      if (editingProduct) {
        return api.patch<ProductItem>(`/products/${editingProduct.id}`, payload);
      }
      return api.post<ProductItem>('/products', payload);
    },
    onSuccess: () => {
      toast.success(editingProduct ? 'Product updated.' : 'Product added.');
      setProductModalOpen(false);
      setEditingProduct(null);
      void queryClient.invalidateQueries({ queryKey: ['products'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Could not save product'),
  });

  const deleteProductMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/products/${id}`),
    onSuccess: () => {
      toast.success('Product deleted.');
      void queryClient.invalidateQueries({ queryKey: ['products'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Could not delete product'),
  });

  const previewCsvMutation = useMutation({
    mutationFn: (csv_content: string) =>
      api.post<ProductCSVPreviewResponse>('/products/csv/preview', { csv_content }),
    onSuccess: (data) => {
      setCsvPreview(data);
      setCsvMapping(data.suggested_mapping);
    },
    onError: (err: ApiError) => toast.error(err.message || 'Invalid CSV content'),
  });

  const importCsvMutation = useMutation({
    mutationFn: () =>
      api.post<{ items: ProductItem[]; total: number }>('/products/csv/import', {
        csv_content: csvRaw,
        column_mapping: csvMapping,
      }),
    onSuccess: (res) => {
      toast.success(`Imported ${res.total} products cleanly.`);
      setCsvModalOpen(false);
      setCsvRaw('');
      setCsvPreview(null);
      void queryClient.invalidateQueries({ queryKey: ['products'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'CSV import failed'),
  });

  const savePolicyMutation = useMutation({
    mutationFn: () => {
      const paymentList = policyForm.payment_methods_text
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const holidays = policyForm.holiday_dates
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
        .map((date) => ({ date, closed: true }));
      return api.put<BusinessPolicyItem>('/knowledge/policies', {
        delivery_policy: policyForm.delivery_policy.trim() || null,
        delivery_charges: {
          kathmandu_valley: policyForm.kathmandu_charge ? Number(policyForm.kathmandu_charge) : null,
          outside_valley: policyForm.outside_valley_charge ? Number(policyForm.outside_valley_charge) : null,
        },
        return_policy: policyForm.return_policy.trim() || null,
        payment_methods: paymentList,
        contact_info: {
          phone: policyForm.contact_phone.trim() || null,
          email: policyForm.contact_email.trim() || null,
          address: policyForm.store_address.trim() || null,
        },
        hours_exceptions: holidays,
        discount_rules: policyForm.discount_notes.trim()
          ? { summary: policyForm.discount_notes.trim() }
          : null,
      });
    },
    onSuccess: () => {
      toast.success('Structured business policies saved.');
      void queryClient.invalidateQueries({ queryKey: ['kb-policies'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to save policies'),
  });

  const testKbMutation = useMutation({
    mutationFn: () =>
      api.post<KnowledgeTestResponse>('/knowledge/test', {
        query: testQuery.trim(),
        top_k: 5,
      }),
    onSuccess: (data) => setTestResult(data),
    onError: (err: ApiError) => toast.error(err.message || 'Retrieval test failed'),
  });

  const handleFileChange = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    Array.from(files).forEach((f) => uploadMutation.mutate(f));
  };

  const openNewProduct = () => {
    setEditingProduct(null);
    setProdForm({
      name: '',
      description: '',
      category: '',
      sku: '',
      price: '',
      currency: activeBusiness?.currency || 'NPR',
      availability_status: 'in_stock',
      stock_quantity: '',
    });
    setProductModalOpen(true);
  };

  const openEditProduct = (p: ProductItem) => {
    setEditingProduct(p);
    setProdForm({
      name: p.name,
      description: p.description || '',
      category: p.category || '',
      sku: p.sku || '',
      price: p.price !== null ? String(p.price) : '',
      currency: p.currency || 'NPR',
      availability_status: p.availability_status,
      stock_quantity: p.stock_quantity !== null ? String(p.stock_quantity) : '',
    });
    setProductModalOpen(true);
  };

  const tabs = [
    { id: 'documents', label: 'Documents & FAQs', icon: <FileText className="w-4 h-4" /> },
    ...(canViewProducts
      ? [{ id: 'products', label: 'Products & Catalog', icon: <Package className="w-4 h-4" /> }]
      : []),
    { id: 'policies', label: 'Business Policies', icon: <ShieldCheck className="w-4 h-4" /> },
    { id: 'test', label: 'Test Retrieval', icon: <FlaskConical className="w-4 h-4" /> },
  ];

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader
        title="Knowledge Base"
        description="Manage verified documents, FAQs, product prices, and policies used to ground AI replies."
        actions={
          canManageKB && tab === 'documents' ? (
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => reembedMutation.mutate()}
                loading={reembedMutation.isPending}
                icon={<RefreshCw className="w-4 h-4" />}
              >
                Re-index All
              </Button>
              <Button
                size="sm"
                onClick={() => setTextModalOpen(true)}
                icon={<Plus className="w-4 h-4" />}
              >
                Add Text / FAQ
              </Button>
            </div>
          ) : undefined
        }
      />

      <Tabs tabs={tabs} activeTab={tab} onChange={setTab} />

      {/* DOCUMENTS TAB */}
      {tab === 'documents' && (
        <div className="space-y-4">
          {canManageKB && (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                handleFileChange(e.dataTransfer.files);
              }}
              className={`border-2 border-dashed rounded-xl p-6 text-center transition-colors ${
                dragOver ? 'border-accent-500 bg-accent-50/40' : 'border-gray-300 bg-white'
              }`}
            >
              <Upload className="w-8 h-8 mx-auto text-gray-400 mb-2" />
              <p className="text-sm font-medium text-gray-800">
                Drag and drop PDF, DOCX, TXT, MD, or CSV files here
              </p>
              <p className="text-xs text-gray-500 mt-1">
                Supports English and Nepali (UTF-8 Devanagari). Files are validated, chunked, and tenant-isolated.
              </p>
              <label className="inline-block mt-3">
                <input
                  type="file"
                  accept=".pdf,.txt,.md,.docx,.csv"
                  className="hidden"
                  onChange={(e) => handleFileChange(e.target.files)}
                />
                <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-primary-900 text-white text-xs font-medium cursor-pointer hover:bg-primary-800">
                  {uploadMutation.isPending ? 'Uploading...' : 'Choose File'}
                </span>
              </label>
            </div>
          )}

          <div className="flex items-center gap-3">
            <div className="flex-1 max-w-sm">
              <Input
                value={docSearch}
                onChange={(e) => setDocSearch(e.target.value)}
                placeholder="Search documents (English or नेपाली)..."
                leftIcon={<Search className="w-4 h-4" />}
              />
            </div>
          </div>

          {docsQuery.isLoading ? (
            <div className="flex justify-center py-10">
              <Spinner />
            </div>
          ) : (docsQuery.data?.items || []).length === 0 ? (
            <EmptyState
              icon={<BookOpen className="w-10 h-10" />}
              title="No knowledge documents yet"
              description="Upload brochures, menus, price sheets, or FAQs so the AI never guesses answers."
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {(docsQuery.data?.items || []).map((doc) => (
                <Card key={doc.id}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <h3 className="font-semibold text-sm text-gray-900 truncate">{doc.title}</h3>
                        <Badge variant={STATUS_BADGE[doc.status] || 'default'}>{doc.status}</Badge>
                      </div>
                      <p className="text-xs text-gray-500 mt-1">
                        Type: {doc.source_type} • Chunks: {doc.chunk_count} • v{doc.version}
                      </p>
                      {doc.error && (
                        <p className="text-xs text-error-600 mt-1">{doc.error}</p>
                      )}
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Preview ${doc.title}`}
                        onClick={() => setPreviewDocId(doc.id)}
                        icon={<Eye className="w-4 h-4" />}
                      />
                      {canManageKB && (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Delete ${doc.title}`}
                          onClick={() => deleteDocMutation.mutate(doc.id)}
                          icon={<Trash2 className="w-4 h-4 text-error-600" />}
                        />
                      )}
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {/* PRODUCTS TAB */}
      {tab === 'products' && canViewProducts && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="w-full sm:w-72">
              <Input
                value={prodSearch}
                onChange={(e) => setProdSearch(e.target.value)}
                placeholder="Search products, SKU, category..."
                leftIcon={<Search className="w-4 h-4" />}
              />
            </div>
            {canManageProducts && (
              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" onClick={() => setCsvModalOpen(true)}>
                  Import CSV
                </Button>
                <Button size="sm" onClick={openNewProduct} icon={<Plus className="w-4 h-4" />}>
                  Add Product
                </Button>
              </div>
            )}
          </div>

          {productsQuery.isLoading ? (
            <div className="flex justify-center py-10">
              <Spinner />
            </div>
          ) : (productsQuery.data?.items || []).length === 0 ? (
            <EmptyState
              icon={<Package className="w-10 h-10" />}
              title="No products in catalog"
              description="Add verified products and prices here or import from CSV so AI quotes exact prices."
            />
          ) : (
            <Card>
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="text-xs text-gray-500 uppercase border-b border-gray-200">
                    <tr>
                      <th className="py-2.5 pr-4">Product</th>
                      <th className="py-2.5 pr-4">SKU / Category</th>
                      <th className="py-2.5 pr-4">Price</th>
                      <th className="py-2.5 pr-4">Availability</th>
                      {canManageProducts && <th className="py-2.5 text-right">Actions</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {(productsQuery.data?.items || []).map((p) => (
                      <tr key={p.id}>
                        <td className="py-3 pr-4">
                          <p className="font-medium text-gray-900">{p.name}</p>
                          {p.description && (
                            <p className="text-xs text-gray-500 truncate max-w-xs">{p.description}</p>
                          )}
                        </td>
                        <td className="py-3 pr-4 text-xs text-gray-600">
                          {p.sku || '—'} {p.category ? `• ${p.category}` : ''}
                        </td>
                        <td className="py-3 pr-4 font-medium text-gray-900">
                          {p.price !== null ? `${p.currency} ${p.price.toLocaleString()}` : 'Not set'}
                        </td>
                        <td className="py-3 pr-4">
                          <Badge
                            variant={p.availability_status === 'in_stock' ? 'success' : 'warning'}
                          >
                            {p.availability_status.replace(/_/g, ' ')}
                          </Badge>
                        </td>
                        {canManageProducts && (
                          <td className="py-3 text-right space-x-2">
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => openEditProduct(p)}
                            >
                              Edit
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => deleteProductMutation.mutate(p.id)}
                              icon={<Trash2 className="w-4 h-4 text-error-600" />}
                            />
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      )}

      {/* POLICIES TAB */}
      {tab === 'policies' && (
        <Card>
          {policyQuery.isLoading ? (
            <div className="flex justify-center py-8">
              <Spinner />
            </div>
          ) : (
            <div className="space-y-4 max-w-3xl">
              <Textarea
                label="Delivery Policy"
                value={policyForm.delivery_policy}
                disabled={!canManageKB}
                onChange={(e) => setPolicyForm({ ...policyForm, delivery_policy: e.target.value })}
                placeholder="e.g. Same-day delivery inside Kathmandu Valley for orders before 2 PM..."
              />
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Kathmandu Valley Delivery Charge (NPR)"
                  type="number"
                  value={policyForm.kathmandu_charge}
                  disabled={!canManageKB}
                  onChange={(e) =>
                    setPolicyForm({ ...policyForm, kathmandu_charge: e.target.value })
                  }
                />
                <Input
                  label="Outside Valley Delivery Charge (NPR)"
                  type="number"
                  value={policyForm.outside_valley_charge}
                  disabled={!canManageKB}
                  onChange={(e) =>
                    setPolicyForm({ ...policyForm, outside_valley_charge: e.target.value })
                  }
                />
              </div>
              <Textarea
                label="Return / Exchange Policy"
                value={policyForm.return_policy}
                disabled={!canManageKB}
                onChange={(e) => setPolicyForm({ ...policyForm, return_policy: e.target.value })}
                placeholder="e.g. 7-day size exchange with unused tags intact."
              />
              <Input
                label="Accepted Payment Methods (comma-separated)"
                value={policyForm.payment_methods_text}
                disabled={!canManageKB}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, payment_methods_text: e.target.value })
                }
              />
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <Input
                  label="Support Phone"
                  value={policyForm.contact_phone}
                  disabled={!canManageKB}
                  onChange={(e) => setPolicyForm({ ...policyForm, contact_phone: e.target.value })}
                />
                <Input
                  label="Support Email"
                  value={policyForm.contact_email}
                  disabled={!canManageKB}
                  onChange={(e) => setPolicyForm({ ...policyForm, contact_email: e.target.value })}
                />
                <Input
                  label="Store Address"
                  value={policyForm.store_address}
                  disabled={!canManageKB}
                  onChange={(e) => setPolicyForm({ ...policyForm, store_address: e.target.value })}
                />
              </div>
              <Input
                label="Holiday Closed Dates (YYYY-MM-DD, comma-separated)"
                value={policyForm.holiday_dates}
                disabled={!canManageKB}
                onChange={(e) => setPolicyForm({ ...policyForm, holiday_dates: e.target.value })}
              />
              <Input
                label="Approved Discount Rules Summary"
                value={policyForm.discount_notes}
                disabled={!canManageKB}
                onChange={(e) => setPolicyForm({ ...policyForm, discount_notes: e.target.value })}
              />
              {canManageKB && (
                <Button
                  onClick={() => savePolicyMutation.mutate()}
                  loading={savePolicyMutation.isPending}
                >
                  Save Structured Policies
                </Button>
              )}
            </div>
          )}
        </Card>
      )}

      {/* TEST RETRIEVAL TAB */}
      {tab === 'test' && (
        <Card>
          <div className="space-y-4 max-w-3xl">
            <p className="text-sm text-gray-600">
              Query your business knowledge base & products directly without calling the reply LLM.
            </p>
            <div className="flex gap-2">
              <div className="flex-1">
                <Input
                  value={testQuery}
                  onChange={(e) => setTestQuery(e.target.value)}
                  placeholder="Ask in English, Nepali, or romanized Nepali (e.g. Delivery charge kati chha?)..."
                />
              </div>
              <Button
                onClick={() => testKbMutation.mutate()}
                disabled={!testQuery.trim()}
                loading={testKbMutation.isPending}
              >
                Search Knowledge
              </Button>
            </div>

            {testResult && (
              <div className="space-y-3 pt-2">
                <div className="flex items-center gap-2">
                  <Badge variant={testResult.has_relevant_knowledge ? 'success' : 'warning'}>
                    {testResult.has_relevant_knowledge
                      ? 'Relevant knowledge found'
                      : testResult.message || 'No relevant knowledge'}
                  </Badge>
                </div>

                {testResult.matched_products.length > 0 && (
                  <div className="rounded-lg bg-gray-50 p-3 border border-gray-200">
                    <p className="text-xs font-semibold text-gray-600 mb-1.5">Matched Products</p>
                    <ul className="text-sm space-y-1">
                      {testResult.matched_products.map((mp, idx) => (
                        <li key={idx}>
                          {String(mp.name)} — {String(mp.currency)} {String(mp.price)} (
                          {String(mp.availability_status)})
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {testResult.sources.map((src, i) => (
                  <div key={i} className="rounded-lg border border-gray-200 p-3 bg-white">
                    <div className="flex items-center justify-between text-xs text-gray-500 mb-1">
                      <span className="font-medium text-gray-800">{src.document_title}</span>
                      <span>
                        {src.page ? `p.${src.page} • ` : ''}score {src.score}
                      </span>
                    </div>
                    <p className="text-sm text-gray-700 whitespace-pre-wrap">{src.content}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      )}

      {/* Chunk Preview Drawer */}
      <Drawer
        open={!!previewDocId}
        onClose={() => setPreviewDocId(null)}
        title={previewDocQuery.data?.title || 'Document Chunks'}
      >
        {previewDocQuery.isLoading ? (
          <div className="flex justify-center py-8">
            <Spinner />
          </div>
        ) : (
          <div className="space-y-3">
            {(previewDocQuery.data?.chunks || []).map((ch) => (
              <div key={ch.id} className="rounded-lg border border-gray-200 p-3 text-xs space-y-1">
                <div className="flex justify-between text-gray-500">
                  <span>Chunk #{ch.chunk_index + 1}</span>
                  <span>{ch.token_count ?? 0} tokens</span>
                </div>
                <p className="text-sm text-gray-800 whitespace-pre-wrap">{ch.content}</p>
              </div>
            ))}
          </div>
        )}
      </Drawer>

      {/* Add Text/FAQ Modal */}
      <Modal
        open={textModalOpen}
        onClose={() => setTextModalOpen(false)}
        title="Add Text or FAQ Entry"
      >
        <div className="space-y-3">
          <Input
            label="Title"
            value={textTitle}
            onChange={(e) => setTextTitle(e.target.value)}
            placeholder="e.g. Store FAQs & Sizing Guide"
          />
          <Select
            label="Source Type"
            value={textSourceType}
            onChange={(e) => setTextSourceType(e.target.value as 'text' | 'faq' | 'manual')}
            options={[
              { value: 'text', label: 'General Knowledge Text' },
              { value: 'faq', label: 'FAQ' },
              { value: 'manual', label: 'Manual Guide' },
            ]}
          />
          <Textarea
            label="Content (English or नेपाली)"
            rows={6}
            value={textContent}
            onChange={(e) => setTextContent(e.target.value)}
            placeholder="Paste verified Q&A or product details..."
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setTextModalOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={() => addTextMutation.mutate()}
              loading={addTextMutation.isPending}
              disabled={!textTitle.trim() || !textContent.trim()}
            >
              Save & Index
            </Button>
          </div>
        </div>
      </Modal>

      {/* Product Modal */}
      <Modal
        open={productModalOpen}
        onClose={() => setProductModalOpen(false)}
        title={editingProduct ? 'Edit Product' : 'Add Product'}
      >
        <div className="space-y-3">
          <Input
            label="Product Name"
            value={prodForm.name}
            onChange={(e) => setProdForm({ ...prodForm, name: e.target.value })}
          />
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="Price"
              type="number"
              value={prodForm.price}
              onChange={(e) => setProdForm({ ...prodForm, price: e.target.value })}
            />
            <Input
              label="Currency"
              value={prodForm.currency}
              onChange={(e) => setProdForm({ ...prodForm, currency: e.target.value })}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="SKU"
              value={prodForm.sku}
              onChange={(e) => setProdForm({ ...prodForm, sku: e.target.value })}
            />
            <Select
              label="Availability"
              value={prodForm.availability_status}
              onChange={(e) =>
                setProdForm({
                  ...prodForm,
                  availability_status: e.target.value as ProductItem['availability_status'],
                })
              }
              options={[
                { value: 'in_stock', label: 'In Stock' },
                { value: 'out_of_stock', label: 'Out of Stock' },
                { value: 'preorder', label: 'Pre-order' },
                { value: 'discontinued', label: 'Discontinued' },
              ]}
            />
          </div>
          <Input
            label="Category"
            value={prodForm.category}
            onChange={(e) => setProdForm({ ...prodForm, category: e.target.value })}
          />
          <Textarea
            label="Description"
            value={prodForm.description}
            onChange={(e) => setProdForm({ ...prodForm, description: e.target.value })}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setProductModalOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={() => saveProductMutation.mutate()}
              loading={saveProductMutation.isPending}
              disabled={!prodForm.name.trim()}
            >
              Save Product
            </Button>
          </div>
        </div>
      </Modal>

      {/* CSV Import Wizard Modal */}
      <Modal
        open={csvModalOpen}
        onClose={() => setCsvModalOpen(false)}
        title="Import Products from CSV"
        size="lg"
      >
        <div className="space-y-4">
          <Textarea
            label="Paste CSV Content (with header row)"
            rows={5}
            value={csvRaw}
            onChange={(e) => setCsvRaw(e.target.value)}
            placeholder="name,price,currency,sku,availability_status&#10;Wool Sweater,1800,NPR,WS-01,in_stock"
          />
          <div className="flex justify-end">
            <Button
              variant="outline"
              size="sm"
              disabled={!csvRaw.trim()}
              loading={previewCsvMutation.isPending}
              onClick={() => previewCsvMutation.mutate(csvRaw)}
            >
              Preview & Map Columns
            </Button>
          </div>

          {csvPreview && (
            <div className="space-y-3 border-t border-gray-200 pt-3">
              <p className="text-xs text-gray-600">
                Detected {csvPreview.total_rows} rows. Verify column mapping:
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {['name', 'price', 'currency', 'sku', 'category', 'availability_status'].map(
                  (field) => (
                    <Select
                      key={field}
                      label={field}
                      value={csvMapping[field] || ''}
                      onChange={(e) =>
                        setCsvMapping({ ...csvMapping, [field]: e.target.value || null })
                      }
                      options={[
                        { value: '', label: '(ignore)' },
                        ...csvPreview.headers.map((h) => ({ value: h, label: h })),
                      ]}
                    />
                  )
                )}
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button variant="outline" onClick={() => setCsvModalOpen(false)}>
                  Cancel
                </Button>
                <Button
                  onClick={() => importCsvMutation.mutate()}
                  loading={importCsvMutation.isPending}
                  icon={<CheckCircle2 className="w-4 h-4" />}
                >
                  Import {csvPreview.total_rows} Products
                </Button>
              </div>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}
