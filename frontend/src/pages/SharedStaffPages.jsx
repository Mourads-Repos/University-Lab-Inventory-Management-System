import React, { useEffect, useState, useCallback } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import AppShell from "../components/AppShell";
import StatusPill from "../components/StatusPill";
import Modal from "../components/Modal";
import { apiRequest, downloadCsv } from "../api/client";
import { useAuth } from "../context/AuthContext";

// =========================================================================
// SCREENS 17 (Tech) & 29 (Admin): Inventory Management
// =========================================================================
export function InventoryManagementPage({ isAdmin = false }) {
  const [params] = useSearchParams();
  const { refreshBadges } = useAuth();
  const base = isAdmin ? "/admin" : "/tech";

  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [restockItem, setRestockItem] = useState(null);
  const [restockQty, setRestockQty] = useState(25);
  const [restockSerials, setRestockSerials] = useState("");
  const [removeTarget, setRemoveTarget] = useState(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  const load = useCallback((query = q) => {
    setLoading(true);
    setError("");
    const qs = query.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
    apiRequest(`/api/inventory${qs}`)
      .then((res) => {
        const list = res.items || [];
        setItems(list);
        const restockParam = params.get("restock");
        if (restockParam) {
          const found = list.find((x) => String(x.id) === restockParam);
          if (found) setRestockItem(found);
        }
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [q, params]);

  useEffect(() => {
    load("");
  }, []);

  const handleRestock = async (e) => {
    e.preventDefault();
    if (!restockItem) return;
    setError("");
    setInfo("");
    try {
      const body =
        restockItem.type === "consumable"
          ? { quantity_to_add: Number(restockQty), new_serial_ids: [] }
          : {
              quantity_to_add: 0,
              new_serial_ids: restockSerials
                .split(/[\n,]/)
                .map((s) => s.trim())
                .filter(Boolean),
            };
      const res = await apiRequest(`/api/inventory/${restockItem.id}/restock`, { method: "POST", body });
      setInfo(res.message);
      setRestockItem(null);
      setRestockSerials("");
      load(q);
      refreshBadges();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleMaintenance = async (item) => {
    const damagedUnit = (item.units || []).find((u) => u.status === "Damaged");
    if (!damagedUnit) return;
    setError("");
    setInfo("");
    try {
      const res = await apiRequest(`/api/inventory/units/${damagedUnit.id}/maintenance`, { method: "POST" });
      setInfo(res.message);
      load(q);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleConfirmRemove = async () => {
    if (!removeTarget) return;
    setError("");
    setInfo("");
    try {
      const res = await apiRequest(`/api/inventory/${removeTarget.id}`, { method: "DELETE" });
      setInfo(res.message);
      setRemoveTarget(null);
      load(q);
      refreshBadges();
    } catch (err) {
      setError(err.message);
      setRemoveTarget(null);
    }
  };

  return (
    <AppShell
      title={isAdmin ? "Admin: Inventory Management" : "Inventory Management"}
      screenNumber={isAdmin ? 29 : 17}
    >
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          type="text"
          className="input-field max-w-md flex-1"
          placeholder="Search inventory by name, category or serial ID..."
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            load(e.target.value);
          }}
        />
        <Link to={`${base}/inventory/new`} className="btn-primary">
          + Add item
        </Link>
        <button
          type="button"
          onClick={() => items[0] && setRestockItem(items[0])}
          className="btn-secondary"
        >
          Restock
        </button>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      {info && <div className="mb-4 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{info}</div>}

      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Item (grouped by name)</th>
              <th className="px-4 py-3 font-semibold">Type</th>
              <th className="px-4 py-3 font-semibold">Available / Total</th>
              <th className="px-4 py-3 font-semibold">Min. threshold</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">Loading inventory...</td></tr>
            ) : items.length === 0 ? (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">No inventory items found.</td></tr>
            ) : (
              items.map((it) => (
                <tr key={it.id} className="hover:bg-blue-50/40">
                  <td className="px-4 py-3 font-medium text-ink">
                    {it.name}
                    <div className="text-xs text-muted">{it.category_name}</div>
                  </td>
                  <td className="px-4 py-3 capitalize">{it.type}</td>
                  <td className="px-4 py-3">
                    {it.type === "consumable"
                      ? `${it.available} units`
                      : `${it.available} / ${it.total}${it.damaged_count > 0 ? ` (${it.damaged_count} Damaged)` : ""}`}
                  </td>
                  <td className="px-4 py-3">{it.effective_min_threshold}</td>
                  <td className="px-4 py-3"><StatusPill status={it.inventory_status_label} /></td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
                      <Link to={`${base}/inventory/${it.id}/edit`} className="text-steel hover:underline">Edit</Link>
                      <span className="text-line">|</span>
                      <button type="button" onClick={() => setRestockItem(it)} className="text-steel hover:underline">
                        Restock
                      </button>
                      {it.damaged_count > 0 && (
                        <>
                          <span className="text-line">|</span>
                          <button type="button" onClick={() => handleMaintenance(it)} className="text-amber-700 hover:underline">
                            Set to Under Maintenance
                          </button>
                        </>
                      )}
                      <span className="text-line">|</span>
                      <button type="button" onClick={() => setRemoveTarget(it)} className="text-red-700 hover:underline">
                        Remove
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-xs text-muted">
        Equipment units sharing the same name and category are grouped into one row; Edit opens Screen {isAdmin ? 30 : 18}.
        Remove is blocked if any unit has an active loan or approved request, while preserving historical logs.
      </p>

      {/* Restock Modal */}
      <Modal open={!!restockItem} title={restockItem ? `Restock — ${restockItem.name}` : ""} onClose={() => setRestockItem(null)}>
        {restockItem && (
          <form onSubmit={handleRestock} className="space-y-4">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Item</label>
              <select
                className="input-field"
                value={restockItem.id}
                onChange={(e) => setRestockItem(items.find((x) => String(x.id) === e.target.value))}
              >
                {items.map((x) => (
                  <option key={x.id} value={x.id}>{x.name} ({x.type})</option>
                ))}
              </select>
            </div>
            {restockItem.type === "consumable" ? (
              <div>
                <label className="mb-1 block text-sm font-semibold text-navy">Quantity to add</label>
                <input
                  type="number"
                  min={1}
                  className="input-field w-40"
                  value={restockQty}
                  onChange={(e) => setRestockQty(e.target.value)}
                  required
                />
              </div>
            ) : (
              <div>
                <label className="mb-1 block text-sm font-semibold text-navy">New physical unit Serial ID(s)</label>
                <textarea
                  rows={3}
                  className="input-field"
                  placeholder="Enter comma-separated or one-per-line serial IDs (e.g. ARD-0050, ARD-0051)"
                  value={restockSerials}
                  onChange={(e) => setRestockSerials(e.target.value)}
                  required
                />
              </div>
            )}
            <div className="flex gap-3">
              <button type="submit" className="btn-success">Confirm restock</button>
              <button type="button" onClick={() => setRestockItem(null)} className="btn-secondary">Cancel</button>
            </div>
          </form>
        )}
      </Modal>

      {/* Remove Confirmation Modal */}
      <Modal open={!!removeTarget} title="Confirm item removal" onClose={() => setRemoveTarget(null)}>
        {removeTarget && (
          <div className="space-y-4 text-sm">
            <p>
              Remove <strong>{removeTarget.name}</strong> from the active catalog? Historical loan and audit records will
              be preserved. Removal is blocked if any unit has an active loan or approved request.
            </p>
            <div className="flex gap-3">
              <button type="button" onClick={handleConfirmRemove} className="btn-danger">Confirm removal</button>
              <button type="button" onClick={() => setRemoveTarget(null)} className="btn-secondary">Cancel</button>
            </div>
          </div>
        )}
      </Modal>
    </AppShell>
  );
}

// =========================================================================
// SCREENS 18 (Tech) & 30 (Admin): Add / Edit Item
// =========================================================================
export function AddEditItemPage({ isAdmin = false }) {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const base = isAdmin ? "/admin" : "/tech";

  const [categories, setCategories] = useState([]);
  const [name, setName] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [type, setType] = useState("equipment");
  const [serialIdsText, setSerialIdsText] = useState("");
  const [units, setUnits] = useState([]);
  const [newSerial, setNewSerial] = useState("");
  const [quantity, setQuantity] = useState(50);
  const [minThreshold, setMinThreshold] = useState("");
  const [maxLoanDays, setMaxLoanDays] = useState("");
  const [status, setStatus] = useState("Available");
  const [description, setDescription] = useState("");
  const [photoFile, setPhotoFile] = useState(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiRequest("/api/categories").then((res) => {
      const list = res.items || [];
      setCategories(list);
      if (!isEdit && list.length > 0) setCategoryId(String(list[0].id));
    });
    if (isEdit) {
      apiRequest(`/api/inventory/${id}`)
        .then((it) => {
          setName(it.name);
          setCategoryId(String(it.category_id));
          setType(it.type);
          setQuantity(it.quantity);
          setMinThreshold(it.min_threshold !== null ? String(it.min_threshold) : "");
          setMaxLoanDays(it.max_loan_days !== null ? String(it.max_loan_days) : "");
          setDescription(it.description || "");
          setUnits(it.units || []);
        })
        .catch((err) => setError(err.message));
    }
  }, [id, isEdit]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      let saved;
      if (!isEdit) {
        const serials = serialIdsText
          .split(/[\n,]/)
          .map((s) => s.trim())
          .filter(Boolean);
        saved = await apiRequest("/api/inventory", {
          method: "POST",
          body: {
            name: name.trim(),
            category_id: Number(categoryId),
            type,
            serial_ids: type === "equipment" ? serials : [],
            quantity: type === "consumable" ? Number(quantity) : 0,
            min_threshold: minThreshold === "" ? null : Number(minThreshold),
            max_loan_days: type === "equipment" && maxLoanDays !== "" ? Number(maxLoanDays) : null,
            status,
            description: description.trim(),
          },
        });
      } else {
        saved = await apiRequest(`/api/inventory/${id}`, {
          method: "PUT",
          body: {
            name: name.trim(),
            category_id: Number(categoryId),
            quantity: type === "consumable" ? Number(quantity) : undefined,
            min_threshold: minThreshold === "" ? null : Number(minThreshold),
            clear_min_threshold: minThreshold === "",
            max_loan_days: type === "equipment" && maxLoanDays !== "" ? Number(maxLoanDays) : null,
            clear_max_loan_days: type === "equipment" && maxLoanDays === "",
            description: description.trim(),
            units: type === "equipment" ? units.map((u) => ({ serial_id: u.serial_id, status: u.status, condition_notes: u.condition_notes || "" })) : undefined,
          },
        });
      }

      if (photoFile && saved?.id) {
        const fd = new FormData();
        fd.append("file", photoFile);
        await apiRequest(`/api/inventory/${saved.id}/photo`, { method: "POST", body: fd });
      }
      navigate(`${base}/inventory`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      title={isAdmin ? "Admin: Add / Edit Item" : "Add / Edit Item"}
      screenNumber={isAdmin ? 30 : 18}
    >
      <div className="mx-auto max-w-3xl card p-6 sm:p-8">
        <h1 className="text-lg font-bold text-navy">{isEdit ? `Edit Item — ${name}` : "Add New Catalog Item"}</h1>
        {error && <div className="mt-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Item name</label>
              <input type="text" className="input-field" value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Category</label>
              <select className="input-field" value={categoryId} onChange={(e) => setCategoryId(e.target.value)} required>
                {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Type</label>
              <select
                className="input-field"
                value={type}
                onChange={(e) => setType(e.target.value)}
                disabled={isEdit}
              >
                <option value="equipment">Equipment (serialized)</option>
                <option value="consumable">Consumable (quantity)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Min. low-stock threshold</label>
              <input
                type="number"
                min={0}
                className="input-field"
                placeholder="Empty = system default"
                value={minThreshold}
                onChange={(e) => setMinThreshold(e.target.value)}
              />
            </div>
            {type === "equipment" ? (
              <div>
                <label className="mb-1 block text-sm font-semibold text-navy">Max loan period (days)</label>
                <input
                  type="number"
                  min={1}
                  className="input-field"
                  placeholder="Empty = system default"
                  value={maxLoanDays}
                  onChange={(e) => setMaxLoanDays(e.target.value)}
                />
              </div>
            ) : (
              <div>
                <label className="mb-1 block text-sm font-semibold text-navy">Quantity</label>
                <input
                  type="number"
                  min={0}
                  className="input-field"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  required
                />
              </div>
            )}
          </div>

          {type === "equipment" && !isEdit && (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="mb-1 block text-sm font-semibold text-navy">Unique Serial / Asset ID(s)</label>
                <input
                  type="text"
                  className="input-field"
                  placeholder="e.g. ARD-0101, ARD-0102"
                  value={serialIdsText}
                  onChange={(e) => setSerialIdsText(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-sm font-semibold text-navy">Initial Status</label>
                <select className="input-field" value={status} onChange={(e) => setStatus(e.target.value)}>
                  <option value="Available">Available</option>
                  <option value="Damaged">Damaged</option>
                  <option value="Under Maintenance">Under Maintenance</option>
                  <option value="Decommissioned">Decommissioned</option>
                </select>
              </div>
            </div>
          )}

          {type === "equipment" && isEdit && (
            <div className="rounded-md border border-line bg-canvas p-4">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm font-bold text-navy">Physical Equipment Units ({units.length})</span>
                <div className="flex gap-2">
                  <input
                    type="text"
                    className="input-field w-44 py-1 text-xs"
                    placeholder="New serial ID"
                    value={newSerial}
                    onChange={(e) => setNewSerial(e.target.value)}
                  />
                  <button
                    type="button"
                    onClick={() => {
                      if (!newSerial.trim()) return;
                      setUnits((prev) => [...prev, { serial_id: newSerial.trim(), status: "Available", condition_notes: "" }]);
                      setNewSerial("");
                    }}
                    className="btn-secondary px-3 py-1 text-xs"
                  >
                    + Add unit
                  </button>
                </div>
              </div>
              <div className="max-h-48 space-y-2 overflow-y-auto">
                {units.map((u, idx) => (
                  <div key={u.serial_id} className="flex flex-wrap items-center gap-2 rounded bg-white p-2 text-xs">
                    <span className="w-28 font-mono font-bold text-navy">{u.serial_id}</span>
                    {u.status === "Loaned" ? (
                      <StatusPill status="Loaned" />
                    ) : (
                      <select
                        className="input-field w-44 py-1 text-xs"
                        value={u.status}
                        onChange={(e) => {
                          const next = [...units];
                          next[idx] = { ...u, status: e.target.value };
                          setUnits(next);
                        }}
                      >
                        <option value="Available">Available</option>
                        <option value="Damaged">Damaged</option>
                        <option value="Under Maintenance">Under Maintenance</option>
                        <option value="Decommissioned">Decommissioned</option>
                      </select>
                    )}
                    <input
                      type="text"
                      className="input-field flex-1 py-1 text-xs"
                      placeholder="Condition notes"
                      value={u.condition_notes || ""}
                      onChange={(e) => {
                        const next = [...units];
                        next[idx] = { ...u, condition_notes: e.target.value };
                        setUnits(next);
                      }}
                    />
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Description</label>
            <textarea rows={3} className="input-field" value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>

          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Item photo (optional — JPG/PNG, max 2 MB)</label>
            <input type="file" accept=".jpg,.jpeg,.png" onChange={(e) => setPhotoFile(e.target.files?.[0] || null)} className="text-sm" />
          </div>

          <div className="flex gap-3 pt-2">
            <button type="submit" disabled={submitting} className="btn-primary">
              {submitting ? "Saving..." : "Save item"}
            </button>
            <Link to={`${base}/inventory`} className="btn-secondary">Cancel</Link>
          </div>
        </form>
      </div>
    </AppShell>
  );
}

// =========================================================================
// SCREENS 20 (Tech) & 33 (Admin): Reports and Audit History
// =========================================================================
export function ReportsPage({ isAdmin = false }) {
  const [reportType, setReportType] = useState("custody_history");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [report, setReport] = useState({ columns: [], rows: [], total: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const buildParams = () => {
    const p = new URLSearchParams({ type: reportType });
    if (fromDate) p.set("from", fromDate);
    if (toDate) p.set("to", toDate);
    return p;
  };

  const generate = useCallback(() => {
    setLoading(true);
    setError("");
    apiRequest(`/api/reports?${buildParams().toString()}`)
      .then(setReport)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [reportType, fromDate, toDate]);

  useEffect(() => {
    generate();
  }, []);

  const handleExport = async () => {
    setError("");
    try {
      await downloadCsv(`/api/reports/export?${buildParams().toString()}`, `usi_bs_${reportType}.csv`);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <AppShell
      title={isAdmin ? "Admin: Reports and Audit History" : "Reports and Audit History"}
      screenNumber={isAdmin ? 33 : 20}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          generate();
        }}
        className="mb-4 flex flex-wrap items-center gap-3"
      >
        <select className="input-field w-56" value={reportType} onChange={(e) => setReportType(e.target.value)}>
          <option value="custody_history">Item custody history</option>
          <option value="usage_frequency">Usage frequency</option>
          <option value="loss_breakage">Loss and breakage</option>
          <option value="overdue_summary">Overdue summary</option>
        </select>
        <input type="date" className="input-field w-40" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        <input type="date" className="input-field w-40" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        <button type="submit" className="btn-primary">Generate</button>
        <button type="button" onClick={handleExport} disabled={report.rows.length === 0} className="btn-secondary ml-auto">
          Export CSV
        </button>
      </form>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}

      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              {report.columns.map((c) => <th key={c} className="px-4 py-3 font-semibold">{c}</th>)}
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr>
                <td colSpan={Math.max(1, report.columns.length)} className="px-4 py-6 text-center text-muted">
                  Loading report...
                </td>
              </tr>
            ) : report.rows.length === 0 ? (
              <tr>
                <td colSpan={Math.max(1, report.columns.length)} className="px-4 py-6 text-center text-muted">
                  No records found for this report criteria.
                </td>
              </tr>
            ) : (
              report.rows.map((row, idx) => (
                <tr key={idx} className="hover:bg-blue-50/40">
                  {report.columns.map((c) => <td key={c} className="px-4 py-3">{row[c]}</td>)}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </AppShell>
  );
}
