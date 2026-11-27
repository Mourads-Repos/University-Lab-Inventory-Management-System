import React, { useEffect, useState, useCallback } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import AppShell from "../components/AppShell";
import StatusPill from "../components/StatusPill";
import Modal from "../components/Modal";
import { apiRequest } from "../api/client";

// =========================================================================
// SCREEN 21: Instructor Catalog Search
// =========================================================================
export function InstructorCatalogPage() {
  const [q, setQ] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [availableOnly, setAvailableOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [categories, setCategories] = useState([]);
  const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 1 });
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (targetPage = page) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: String(targetPage), page_size: "10" });
      if (q.trim()) params.set("q", q.trim());
      if (categoryId) params.set("category_id", categoryId);
      if (availableOnly) params.set("available_only", "true");
      setData(await apiRequest(`/api/catalog?${params.toString()}`));
    } finally {
      setLoading(false);
    }
  }, [q, categoryId, availableOnly, page]);

  useEffect(() => {
    apiRequest("/api/categories").then((r) => setCategories(r.items || [])).catch(() => {});
  }, []);

  useEffect(() => {
    load(page);
  }, [page]);

  const handleSearch = (e) => {
    e.preventDefault();
    setPage(1);
    load(1);
  };

  return (
    <AppShell title="Instructor Catalog Search" screenNumber={21}>
      <form onSubmit={handleSearch} className="mb-5 flex flex-wrap items-center gap-3">
        <input
          type="text"
          className="input-field max-w-md flex-1"
          placeholder="Search by name, category or serial ID..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select className="input-field w-48" value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
        <label className="flex cursor-pointer items-center gap-2 rounded-md border border-line bg-white px-3 py-2 text-sm">
          <input
            type="checkbox"
            checked={availableOnly}
            onChange={(e) => setAvailableOnly(e.target.checked)}
            className="h-4 w-4 accent-steel"
          />
          <span>Available only</span>
        </label>
        <button type="submit" className="btn-primary">Search</button>
      </form>

      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Item</th>
              <th className="px-4 py-3 font-semibold">Category</th>
              <th className="px-4 py-3 font-semibold">Type</th>
              <th className="px-4 py-3 font-semibold">Available</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">Loading catalog...</td></tr>
            ) : data.items.length === 0 ? (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">No matching items found.</td></tr>
            ) : (
              data.items.map((item) => (
                <tr key={item.id} className="hover:bg-blue-50/40">
                  <td className="px-4 py-3 font-medium text-ink">{item.name}</td>
                  <td className="px-4 py-3 text-muted">{item.category_name}</td>
                  <td className="px-4 py-3 capitalize">{item.type}</td>
                  <td className="px-4 py-3">
                    {item.type === "consumable" ? `${item.available} units` : `${item.available} / ${item.total}`}
                  </td>
                  <td className="px-4 py-3"><StatusPill status={item.status_label} /></td>
                  <td className="px-4 py-3">
                    <Link to={`/instructor/items/${item.id}`} className="font-semibold text-steel hover:underline">
                      View
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted">
        View opens Item Details (Read-Only, Screen 22). Instructors reserve course kits through Course Quotas (Screen 23).
      </p>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 22: Item Details (Read-Only — Instructor)
// =========================================================================
export function InstructorItemDetailsPage() {
  const { id } = useParams();
  const [item, setItem] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest(`/api/catalog/${id}`).then(setItem).catch((err) => setError(err.message));
  }, [id]);

  return (
    <AppShell title="Item Details (Read-Only)" screenNumber={22}>
      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      {!item ? (
        <div className="card p-6 text-sm text-muted">Loading item...</div>
      ) : (
        <div className="card p-6">
          <div className="flex flex-col gap-6 sm:flex-row">
            <div className="flex h-44 w-full shrink-0 items-center justify-center overflow-hidden rounded-md border border-line bg-canvas text-sm text-muted sm:w-56">
              {item.photo_url ? (
                <img src={item.photo_url} alt={item.name} className="h-full w-full object-cover" />
              ) : (
                "Item photo"
              )}
            </div>
            <div className="space-y-2">
              <h1 className="text-2xl font-bold text-navy">{item.name}</h1>
              <p className="text-sm text-ink">
                Category: <strong>{item.category_name}</strong> · Type: <strong className="capitalize">{item.type}</strong>
              </p>
              <div className="flex items-center gap-3 text-sm">
                <span>
                  Available:{" "}
                  <strong>{item.type === "consumable" ? `${item.available} units` : `${item.available} of ${item.total}`}</strong>
                </span>
                <StatusPill status={item.status_label} />
              </div>
              {item.effective_max_loan_days && (
                <p className="text-sm text-muted">Max student loan period: {item.effective_max_loan_days} days</p>
              )}
              {item.description && <p className="text-sm text-muted">{item.description}</p>}
            </div>
          </div>

          <hr className="my-6 border-line" />
          <p className="mb-4 text-sm text-muted">
            Read-only view: instructors do not submit individual student borrow requests. Reserve kits for an academic
            course via Course Quotas.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link to={`/instructor/quotas/new?item_id=${item.id}`} className="btn-primary">
              Request via Course Quotas
            </Link>
            <Link to="/instructor/catalog" className="btn-secondary">
              Back to catalog
            </Link>
          </div>
        </div>
      )}
    </AppShell>
  );
}

// =========================================================================
// SCREEN 23: Instructor Kit Quota Request (Free-text Course field!)
// =========================================================================
export function InstructorQuotaRequestPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [items, setItems] = useState([]);
  const [course, setCourse] = useState("");
  const [itemId, setItemId] = useState(params.get("item_id") || "");
  const [quantity, setQuantity] = useState(10);
  const [neededFrom, setNeededFrom] = useState(new Date().toISOString().slice(0, 10));
  const [neededUntil, setNeededUntil] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 14);
    return d.toISOString().slice(0, 10);
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiRequest("/api/catalog?page_size=100").then((res) => {
      const list = res.items || [];
      setItems(list);
      if (!itemId && list.length > 0) setItemId(String(list[0].id));
    });
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await apiRequest("/api/quotas", {
        method: "POST",
        body: {
          course: course.trim(),
          item_id: Number(itemId),
          quantity: Number(quantity),
          needed_from: neededFrom,
          needed_until: neededUntil,
        },
      });
      navigate("/instructor/quotas");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell title="Instructor Kit Quota Request" screenNumber={23}>
      <div className="mx-auto max-w-2xl card p-6 sm:p-8">
        <h1 className="text-lg font-bold text-navy">New Course Kit Quota Request</h1>
        {error && <div className="mt-4 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div>}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Course</label>
            <input
              type="text"
              className="input-field"
              placeholder="e.g. CSE 211 – Embedded Systems"
              value={course}
              onChange={(e) => setCourse(e.target.value)}
              required
            />
            <p className="mt-1 text-xs text-muted">Enter the course code and title.</p>
          </div>

          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Kit / item</label>
            <select className="input-field" value={itemId} onChange={(e) => setItemId(e.target.value)} required>
              {items.map((it) => (
                <option key={it.id} value={it.id}>
                  {it.name} ({it.type === "consumable" ? `${it.available} units` : `${it.available}/${it.total} available`})
                </option>
              ))}
            </select>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Quantity</label>
              <input
                type="number"
                min={1}
                className="input-field"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Needed from</label>
              <input
                type="date"
                className="input-field"
                value={neededFrom}
                onChange={(e) => setNeededFrom(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Needed until</label>
              <input
                type="date"
                className="input-field"
                value={neededUntil}
                onChange={(e) => setNeededUntil(e.target.value)}
                required
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-3 pt-2">
            <button type="submit" disabled={submitting} className="btn-primary">
              {submitting ? "Submitting..." : "Submit quota request"}
            </button>
            <Link to="/instructor/quotas" className="btn-secondary">Cancel</Link>
          </div>

          <p className="text-xs text-muted">
            The request goes to the technician Requests Queue (Screen 12) and triggers a new-request alert; the outcome
            arrives on Instructor Notifications (Screen 25) and by email.
          </p>
        </form>
      </div>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 24: My Course Quotas (Status and Usage — Read-Only)
// =========================================================================
export function InstructorQuotasPage() {
  const [quotas, setQuotas] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    apiRequest("/api/quotas/mine")
      .then((res) => setQuotas(res.items || []))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleCancel = async (id) => {
    setError("");
    try {
      await apiRequest(`/api/quotas/${id}/cancel`, { method: "POST" });
      load();
    } catch (err) {
      setError(err.message);
      load();
    }
  };

  return (
    <AppShell title="My Course Quotas (Status and Usage)" screenNumber={24}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-base font-bold text-navy">Course Kit Quotas</h1>
        <Link to="/instructor/quotas/new" className="btn-primary">+ New quota request</Link>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}

      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-3 py-3 font-semibold">Quota</th>
              <th className="px-3 py-3 font-semibold">Course</th>
              <th className="px-3 py-3 font-semibold">Kit / item</th>
              <th className="px-3 py-3 font-semibold">Qty</th>
              <th className="px-3 py-3 font-semibold">Period</th>
              <th className="px-3 py-3 font-semibold">Status</th>
              <th className="px-3 py-3 font-semibold">Issued</th>
              <th className="px-3 py-3 font-semibold">Returned</th>
              <th className="px-3 py-3 font-semibold">Overdue</th>
              <th className="px-3 py-3 font-semibold">Note</th>
              <th className="px-3 py-3 font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={11} className="px-4 py-6 text-center text-muted">Loading quotas...</td></tr>
            ) : quotas.length === 0 ? (
              <tr><td colSpan={11} className="px-4 py-6 text-center text-muted">No course quotas submitted yet.</td></tr>
            ) : (
              quotas.map((q) => (
                <tr key={q.id} className="hover:bg-blue-50/40">
                  <td className="px-3 py-3 font-mono text-xs font-semibold">{q.code}</td>
                  <td className="px-3 py-3 font-medium text-ink">{q.course}</td>
                  <td className="px-3 py-3">{q.item_name}</td>
                  <td className="px-3 py-3">{q.quantity}</td>
                  <td className="px-3 py-3 whitespace-nowrap text-xs">{q.needed_from} – {q.needed_until}</td>
                  <td className="px-3 py-3"><StatusPill status={q.status} /></td>
                  <td className="px-3 py-3">{q.status === "Pending" || q.status === "Rejected" ? "—" : q.issued_count}</td>
                  <td className="px-3 py-3">{q.status === "Pending" || q.status === "Rejected" ? "—" : q.returned_count}</td>
                  <td className="px-3 py-3">{q.status === "Pending" || q.status === "Rejected" ? "—" : q.overdue_count}</td>
                  <td className="px-3 py-3 text-muted">{q.note}</td>
                  <td className="px-3 py-3">
                    {q.status === "Pending" ? (
                      <button type="button" onClick={() => handleCancel(q.id)} className="font-semibold text-red-700 hover:underline">
                        Cancel
                      </button>
                    ) : (
                      <button type="button" onClick={() => setSelected(q)} className="font-semibold text-steel hover:underline">
                        Details
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-xs text-muted">
        View-only usage tracking: Issued totals come from Check-out (Screen 13) and Returned totals from Returns (Screen 14).
      </p>

      <Modal open={!!selected} title={selected ? `Quota ${selected.code} Details` : ""} onClose={() => setSelected(null)}>
        {selected && (
          <div className="space-y-3 text-sm">
            <div className="flex justify-between"><span className="font-semibold text-muted">Course:</span><span>{selected.course}</span></div>
            <div className="flex justify-between"><span className="font-semibold text-muted">Kit / item:</span><span>{selected.item_name} × {selected.quantity}</span></div>
            <div className="flex justify-between"><span className="font-semibold text-muted">Period:</span><span>{selected.needed_from} – {selected.needed_until}</span></div>
            <div className="flex justify-between"><span className="font-semibold text-muted">Status:</span><StatusPill status={selected.status} /></div>
            {selected.status === "Approved" && (
              <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-emerald-900">
                Collect reserved kits at the stockroom desk. Issued: {selected.issued_count} / {selected.quantity} · Returned: {selected.returned_count}.
              </div>
            )}
            {selected.status === "Rejected" && (
              <div className="rounded-md border border-red-200 bg-red-50 p-3 text-red-900">
                <div><strong>Reason:</strong> {selected.rejection_reason}</div>
                <div className="mt-1"><strong>Explanation:</strong> {selected.rejection_message}</div>
              </div>
            )}
          </div>
        )}
      </Modal>
    </AppShell>
  );
}
