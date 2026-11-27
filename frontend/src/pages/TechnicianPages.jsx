import React, { useEffect, useState, useCallback } from "react";
import { Link, useNavigate } from "react-router-dom";
import AppShell from "../components/AppShell";
import StatusPill from "../components/StatusPill";
import Modal from "../components/Modal";
import { apiRequest, downloadCsv } from "../api/client";
import { useAuth } from "../context/AuthContext";

const REJECTION_REASONS = [
  "Insufficient stock",
  "Reserved for lab session",
  "Invalid request dates",
  "Item under maintenance",
  "Other",
];

// =========================================================================
// SCREEN 11: Technician Dashboard (includes Return date column!)
// =========================================================================
export function TechDashboardPage() {
  const { refreshBadges } = useAuth();
  const [data, setData] = useState(null);
  const [rejectTarget, setRejectTarget] = useState(null);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectMsg, setRejectMsg] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  const load = useCallback(() => {
    apiRequest("/api/technician/dashboard")
      .then((res) => {
        setData(res);
        refreshBadges();
      })
      .catch((err) => setError(err.message));
  }, [refreshBadges]);

  useEffect(() => {
    load();
  }, [load]);

  const handleApprove = async (item) => {
    setError("");
    setInfo("");
    try {
      const res = await apiRequest(`/api/technician/requests/${item.kind}/${item.id}/approve`, { method: "POST" });
      setInfo(res.message);
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleConfirmReject = async (e) => {
    e.preventDefault();
    if (!rejectReason || !rejectMsg.trim()) {
      setError("Both rejection reason and explanation are required.");
      return;
    }
    try {
      const res = await apiRequest(`/api/technician/requests/${rejectTarget.kind}/${rejectTarget.id}/reject`, {
        method: "POST",
        body: { reason: rejectReason, message: rejectMsg.trim() },
      });
      setInfo(res.message);
      setRejectTarget(null);
      setRejectReason("");
      setRejectMsg("");
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <AppShell title="Technician Dashboard" screenNumber={11}>
      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      {info && <div className="mb-4 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{info}</div>}

      {!data ? (
        <div className="card p-6 text-sm text-muted">Loading dashboard...</div>
      ) : (
        <div className="space-y-6">
          {/* 4 Summary Cards */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="card flex items-center gap-4 p-5">
              <span className="text-3xl font-bold text-amber-600">{data.counts.pending_requests}</span>
              <span className="text-sm font-medium text-muted">Pending requests</span>
            </div>
            <div className="card flex items-center gap-4 p-5">
              <span className="text-3xl font-bold text-navy">{data.counts.active_loans}</span>
              <span className="text-sm font-medium text-muted">Active loans</span>
            </div>
            <div className="card flex items-center gap-4 p-5">
              <span className="text-3xl font-bold text-red-700">{data.counts.overdue}</span>
              <span className="text-sm font-medium text-muted">Overdue</span>
            </div>
            <div className="card flex items-center gap-4 p-5">
              <span className="text-3xl font-bold text-steel">{data.counts.low_stock}</span>
              <span className="text-sm font-medium text-muted">Low-stock items</span>
            </div>
          </div>

          {/* Pending requests preview (with Pickup AND Return dates!) */}
          <div>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-base font-bold text-navy">Pending requests (latest)</h2>
              <Link to="/tech/requests" className="text-sm font-semibold text-steel hover:underline">
                Open full queue →
              </Link>
            </div>
            <div className="card overflow-x-auto">
              <table className="min-w-full divide-y divide-line text-sm">
                <thead className="bg-steel text-left text-white">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Requester</th>
                    <th className="px-4 py-3 font-semibold">Item / kit</th>
                    <th className="px-4 py-3 font-semibold">Qty</th>
                    <th className="px-4 py-3 font-semibold">Pickup</th>
                    <th className="px-4 py-3 font-semibold">Return</th>
                    <th className="px-4 py-3 font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line bg-white">
                  {data.latest_pending.length === 0 ? (
                    <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">No pending requests.</td></tr>
                  ) : (
                    data.latest_pending.map((r) => (
                      <tr key={`${r.kind}-${r.id}`} className="hover:bg-blue-50/40">
                        <td className="px-4 py-3 font-medium text-ink">{r.requester_name}</td>
                        <td className="px-4 py-3">
                          {r.kind === "quota" ? `Course quota — ${r.course} (${r.item_name})` : r.item_name}
                        </td>
                        <td className="px-4 py-3">{r.quantity}</td>
                        <td className="px-4 py-3 whitespace-nowrap">{r.pickup_date}</td>
                        <td className="px-4 py-3 whitespace-nowrap">{r.return_date || "— (Consumable)"}</td>
                        <td className="px-4 py-3">
                          <div className="flex gap-2">
                            <button type="button" onClick={() => handleApprove(r)} className="btn-success px-3 py-1 text-xs">
                              Approve
                            </button>
                            <button type="button" onClick={() => setRejectTarget(r)} className="btn-danger px-3 py-1 text-xs">
                              Reject
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Recently overdue */}
          <div>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-base font-bold text-navy">Recently overdue</h2>
              <Link to="/tech/alerts" className="text-sm font-semibold text-steel hover:underline">
                Open Alerts →
              </Link>
            </div>
            <div className="card overflow-x-auto">
              <table className="min-w-full divide-y divide-line text-sm">
                <thead className="bg-steel text-left text-white">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Borrower</th>
                    <th className="px-4 py-3 font-semibold">Item</th>
                    <th className="px-4 py-3 font-semibold">Due</th>
                    <th className="px-4 py-3 font-semibold">Days late</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line bg-white">
                  {data.recently_overdue.length === 0 ? (
                    <tr><td colSpan={4} className="px-4 py-5 text-center text-muted">No overdue loans.</td></tr>
                  ) : (
                    data.recently_overdue.map((o) => (
                      <tr key={o.loan_id} className="hover:bg-red-50/40">
                        <td className="px-4 py-3 font-medium">{o.borrower}</td>
                        <td className="px-4 py-3">{o.item}</td>
                        <td className="px-4 py-3">{o.due_date}</td>
                        <td className="px-4 py-3 font-bold text-red-700">{o.days_late}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      <Modal open={!!rejectTarget} title={rejectTarget ? `Reject request ${rejectTarget.code}` : ""} onClose={() => setRejectTarget(null)}>
        <form onSubmit={handleConfirmReject} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Reason</label>
            <select className="input-field" value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} required>
              <option value="">Select a reason...</option>
              {REJECTION_REASONS.map((rs) => <option key={rs} value={rs}>{rs}</option>)}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Explanation (required)</label>
            <textarea
              rows={3}
              className="input-field"
              placeholder="Explain the decision (required)"
              value={rejectMsg}
              onChange={(e) => setRejectMsg(e.target.value)}
              required
            />
          </div>
          <div className="flex gap-3">
            <button type="submit" className="btn-danger">Confirm rejection</button>
            <button type="button" onClick={() => setRejectTarget(null)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 12: Requests Queue (with Return / until date column + Reject modal)
// =========================================================================
export function TechRequestsQueuePage() {
  const { refreshBadges } = useAuth();
  const [tab, setTab] = useState("all");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [rejectTarget, setRejectTarget] = useState(null);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectMsg, setRejectMsg] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  const load = useCallback((t = tab, updateBadges = false) => {
    setLoading(true);
    setError("");
    apiRequest(`/api/technician/requests?tab=${t}`)
      .then((res) => {
        setData(res);
        if (updateBadges) refreshBadges();
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [tab, refreshBadges]);

  useEffect(() => {
    load(tab, false);
  }, [tab, load]);

  const handleApprove = async (item) => {
    setError("");
    setInfo("");
    try {
      const res = await apiRequest(`/api/technician/requests/${item.kind}/${item.id}/approve`, { method: "POST" });
      setInfo(res.message);
      load(tab, true);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleConfirmReject = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const res = await apiRequest(`/api/technician/requests/${rejectTarget.kind}/${rejectTarget.id}/reject`, {
        method: "POST",
        body: { reason: rejectReason, message: rejectMsg.trim() },
      });
      setInfo(res.message);
      setRejectTarget(null);
      setRejectReason("");
      setRejectMsg("");
      load(tab, true);
    } catch (err) {
      setError(err.message);
    }
  };

  const counts = data?.counts;
  const items = data?.items || [];

  return (
    <AppShell title="Requests Queue" screenNumber={12}>
      <div className="mb-4 flex flex-wrap gap-2">
        <button type="button" onClick={() => setTab("all")} className={tab === "all" ? "btn-primary text-xs" : "btn-secondary text-xs"}>
          All ({counts ? counts.all : "…"})
        </button>
        <button type="button" onClick={() => setTab("borrow_issue")} className={tab === "borrow_issue" ? "btn-primary text-xs" : "btn-secondary text-xs"}>
          Borrow / Issue requests ({counts ? counts.borrow_issue : "…"})
        </button>
        <button type="button" onClick={() => setTab("quota")} className={tab === "quota" ? "btn-primary text-xs" : "btn-secondary text-xs"}>
          Course quota requests ({counts ? counts.quota : "…"})
        </button>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      {info && <div className="mb-4 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{info}</div>}

      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-3 py-3 font-semibold">Request</th>
              <th className="px-3 py-3 font-semibold">Requester</th>
              <th className="px-3 py-3 font-semibold">Item / kit</th>
              <th className="px-3 py-3 font-semibold">Qty</th>
              <th className="px-3 py-3 font-semibold">Pickup / from</th>
              <th className="px-3 py-3 font-semibold">Return / until</th>
              <th className="px-3 py-3 font-semibold">Type</th>
              <th className="px-3 py-3 font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={8} className="px-4 py-6 text-center text-muted">Loading requests...</td></tr>
            ) : items.length === 0 ? (
              <tr><td colSpan={8} className="px-4 py-6 text-center text-muted">No pending requests in this queue.</td></tr>
            ) : (
              items.map((r) => (
                <tr key={`${r.kind}-${r.id}`} className="hover:bg-blue-50/40">
                  <td className="px-3 py-3 font-mono text-xs font-semibold">{r.code}</td>
                  <td className="px-3 py-3 font-medium">{r.requester_name}</td>
                  <td className="px-3 py-3">
                    {r.kind === "quota" ? `Course quota — ${r.course} (${r.item_name})` : r.item_name}
                  </td>
                  <td className="px-3 py-3">{r.quantity}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{r.pickup_date}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{r.return_date || "— (Consumable)"}</td>
                  <td className="px-3 py-3">{r.type_label}</td>
                  <td className="px-3 py-3">
                    <div className="flex gap-2">
                      <button type="button" onClick={() => handleApprove(r)} className="btn-success px-3 py-1 text-xs">
                        Approve
                      </button>
                      <button type="button" onClick={() => setRejectTarget(r)} className="btn-danger px-3 py-1 text-xs">
                        Reject
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <Modal open={!!rejectTarget} title={rejectTarget ? `Reject request ${rejectTarget.code}` : ""} onClose={() => setRejectTarget(null)}>
        <form onSubmit={handleConfirmReject} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Reason</label>
            <select className="input-field" value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} required>
              <option value="">Select a reason...</option>
              {REJECTION_REASONS.map((rs) => <option key={rs} value={rs}>{rs}</option>)}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Explain the decision (required)</label>
            <textarea
              rows={3}
              className="input-field"
              placeholder="Explain the decision (required)"
              value={rejectMsg}
              onChange={(e) => setRejectMsg(e.target.value)}
              required
            />
          </div>
          <div className="flex gap-3">
            <button type="submit" className="btn-danger">Confirm rejection</button>
            <button type="button" onClick={() => setRejectTarget(null)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 13: Dedicated Check-out / Issue Processing
// =========================================================================
export function TechCheckoutPage() {
  const navigate = useNavigate();
  const { refreshBadges } = useAuth();
  const [q, setQ] = useState("");
  const [queue, setQueue] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(null);
  const [serialInput, setSerialInput] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadQueue = useCallback((query = q) => {
    setLoading(true);
    setError("");
    const qs = query.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
    apiRequest(`/api/checkout/queue${qs}`)
      .then((res) => setQueue(res.items || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [q]);

  useEffect(() => {
    loadQueue("");
  }, []);

  const handleOpen = (rec) => {
    setSelected(rec);
    setQuantity(rec.remaining_quantity || rec.quantity);
    if (rec.item_type === "equipment" && rec.available_serials?.length) {
      const count = rec.remaining_quantity || rec.quantity;
      setSerialInput(rec.available_serials.slice(0, count).join(", "));
    } else {
      setSerialInput("");
    }
    setNotes("");
    setError("");
  };

  const handleConfirm = async (e) => {
    e.preventDefault();
    if (!selected) return;
    setError("");
    setSubmitting(true);
    try {
      const serials = serialInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await apiRequest("/api/checkout/confirm", {
        method: "POST",
        body: {
          kind: selected.kind,
          record_id: selected.id,
          quantity: Number(quantity),
          serial_ids: selected.item_type === "consumable" ? [] : serials,
          checkout_notes: notes.trim(),
        },
      });
      await refreshBadges();
      navigate("/tech/dashboard");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell title="Check-out / Issue Processing" screenNumber={13}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          loadQueue(q);
        }}
        className="mb-5 flex flex-wrap gap-3"
      >
        <input
          type="text"
          className="input-field max-w-2xl flex-1"
          placeholder="Enter / scan student ID, request number or item serial ID"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <button type="submit" className="btn-primary">Find</button>
      </form>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}

      {selected && (
        <form onSubmit={handleConfirm} className="card mb-6 space-y-4 p-6">
          <div className="rounded-md border border-line bg-canvas px-4 py-2.5 text-sm font-bold text-navy">
            {selected.kind === "quota" ? `Quota ${selected.code}` : `Request ${selected.code}`} (Approved) ·{" "}
            {selected.requester_name} ({selected.requester_university_id}) · {selected.item_name} × {selected.remaining_quantity} ·{" "}
            Pickup {selected.pickup_date}
            {selected.return_date ? ` · Due ${selected.return_date}` : " · Consumable (No return)"}
          </div>

          {selected.item_type === "equipment" && (
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Assigned unit serial ID(s)</label>
              <input
                type="text"
                className="input-field max-w-xl"
                placeholder="e.g. SRV-0011, SRV-0012"
                value={serialInput}
                onChange={(e) => setSerialInput(e.target.value)}
                required
              />
              <p className="mt-1 text-xs text-muted">
                Available serials: {selected.available_serials?.join(", ") || "None"}
              </p>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Quantity to hand over</label>
              <input
                type="number"
                min={1}
                max={selected.remaining_quantity}
                className="input-field w-36"
                value={quantity}
                onChange={(e) => {
                  const val = e.target.value;
                  setQuantity(val);
                  const n = Number(val);
                  if (selected?.item_type === "equipment" && selected.available_serials?.length && n > 0) {
                    setSerialInput(selected.available_serials.slice(0, n).join(", "));
                  }
                }}
                required
              />
              <p className="mt-1 text-xs text-muted">
                For course quotas, enter the quantity handed over in this batch (remaining: {selected.remaining_quantity}).
              </p>
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Check-out notes</label>
              <input
                type="text"
                className="input-field"
                placeholder="Optional handoff notes (accessories verified)"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button type="submit" disabled={submitting} className="btn-primary">
              {submitting ? "Confirming..." : "Confirm check-out / issue"}
            </button>
            <button type="button" onClick={() => setSelected(null)} className="btn-secondary">Cancel</button>
            <span className="text-xs text-muted">
              Equipment becomes &quot;On loan&quot;; consumables are logged as &quot;Issued&quot; with no return.
            </span>
          </div>
        </form>
      )}

      <h2 className="mb-2 text-base font-bold text-navy">Approved requests waiting for pick-up</h2>
      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Request</th>
              <th className="px-4 py-3 font-semibold">Borrower</th>
              <th className="px-4 py-3 font-semibold">Item / kit</th>
              <th className="px-4 py-3 font-semibold">Type</th>
              <th className="px-4 py-3 font-semibold">Dates</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={7} className="px-4 py-6 text-center text-muted">Loading approved requests...</td></tr>
            ) : queue.length === 0 ? (
              <tr><td colSpan={7} className="px-4 py-6 text-center text-muted">No approved requests waiting for pick-up.</td></tr>
            ) : (
              queue.map((rec) => (
                <tr key={`${rec.kind}-${rec.id}`} className="hover:bg-blue-50/40">
                  <td className="px-4 py-3 font-mono text-xs font-semibold">{rec.code}</td>
                  <td className="px-4 py-3 font-medium">
                    {rec.requester_name} ({rec.requester_university_id})
                  </td>
                  <td className="px-4 py-3">
                    {rec.kind === "quota"
                      ? `Course quota — ${rec.course} (${rec.item_name} × ${rec.remaining_quantity})`
                      : `${rec.item_name} × ${rec.quantity}`}
                  </td>
                  <td className="px-4 py-3">{rec.type_label}</td>
                  <td className="px-4 py-3 whitespace-nowrap text-xs">
                    {rec.pickup_date}{rec.return_date ? ` – ${rec.return_date}` : " (No return)"}
                  </td>
                  <td className="px-4 py-3"><StatusPill status="Approved" /></td>
                  <td className="px-4 py-3">
                    <button type="button" onClick={() => handleOpen(rec)} className="btn-primary px-3 py-1 text-xs">
                      Open
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 14: Dedicated Return Processing
// =========================================================================
export function TechReturnPage() {
  const navigate = useNavigate();
  const { refreshBadges } = useAuth();
  const [q, setQ] = useState("");
  const [activeLoans, setActiveLoans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(null);
  const [quantity, setQuantity] = useState(1);
  const [condition, setCondition] = useState("Good");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadActive = useCallback((query = q) => {
    setLoading(true);
    setError("");
    const qs = query.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
    apiRequest(`/api/returns/active${qs}`)
      .then((res) => setActiveLoans(res.items || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [q]);

  useEffect(() => {
    loadActive("");
  }, []);

  const handleOpen = (ln) => {
    setSelected(ln);
    setQuantity(ln.remaining_to_return || 1);
    setCondition("Good");
    setNotes("");
    setError("");
  };

  const handleConfirm = async (e) => {
    e.preventDefault();
    if (!selected) return;
    setError("");
    setSubmitting(true);
    try {
      await apiRequest("/api/returns/confirm", {
        method: "POST",
        body: {
          loan_id: selected.id,
          quantity: Number(quantity),
          return_condition: condition,
          inspection_notes: notes.trim(),
        },
      });
      await refreshBadges();
      navigate("/tech/dashboard");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell title="Return Processing" screenNumber={14}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          loadActive(q);
        }}
        className="mb-5 flex flex-wrap gap-3"
      >
        <input
          type="text"
          className="input-field max-w-2xl flex-1"
          placeholder="Enter / scan student ID, item serial ID or loan / quota number"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <button type="submit" className="btn-primary">Find</button>
      </form>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}

      {selected && (
        <form onSubmit={handleConfirm} className="card mb-6 space-y-4 p-6">
          <div className="rounded-md border border-line bg-canvas px-4 py-2.5 text-sm font-bold text-navy">
            Loan {selected.code} ({selected.status}) · {selected.borrower_name} ({selected.borrower_university_id}) ·{" "}
            {selected.item_name}{selected.serial_id ? ` (${selected.serial_id})` : ""} · Due {selected.due_date || "—"}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Quantity returned</label>
              <input
                type="number"
                min={1}
                max={selected.remaining_to_return}
                className="input-field w-36"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Return condition</label>
              <select className="input-field" value={condition} onChange={(e) => setCondition(e.target.value)} required>
                <option value="Good">Good — item is returned in working order (→ Available)</option>
                <option value="Damaged">Damaged (→ Damaged)</option>
                <option value="Needs maintenance">Needs maintenance (→ Under Maintenance)</option>
                <option value="Lost">Lost (→ Decommissioned)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Inspection notes</label>
            <textarea
              rows={3}
              className="input-field max-w-2xl"
              placeholder="Optional notes (damage, missing parts)"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button type="submit" disabled={submitting} className="btn-primary">
              {submitting ? "Confirming..." : "Confirm return"}
            </button>
            <button type="button" onClick={() => setSelected(null)} className="btn-secondary">Cancel</button>
            <span className="text-xs text-muted">
              Consumables are issued permanently and do not require return.
            </span>
          </div>
        </form>
      )}

      <h2 className="mb-2 text-base font-bold text-navy">Active &amp; overdue loans waiting for return</h2>
      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Loan / quota</th>
              <th className="px-4 py-3 font-semibold">Borrower</th>
              <th className="px-4 py-3 font-semibold">Item / serial</th>
              <th className="px-4 py-3 font-semibold">Due date</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">Loading active loans...</td></tr>
            ) : activeLoans.length === 0 ? (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">No active loans waiting for return.</td></tr>
            ) : (
              activeLoans.map((ln) => (
                <tr key={ln.id} className="hover:bg-blue-50/40">
                  <td className="px-4 py-3 font-mono text-xs font-semibold">
                    {ln.code}{ln.quota_code ? ` (${ln.quota_code})` : ""}
                  </td>
                  <td className="px-4 py-3 font-medium">
                    {ln.borrower_name} ({ln.borrower_university_id})
                  </td>
                  <td className="px-4 py-3">
                    {ln.item_name}{ln.serial_id ? ` (${ln.serial_id})` : ""}
                  </td>
                  <td className="px-4 py-3">{ln.due_date || "—"}</td>
                  <td className="px-4 py-3"><StatusPill status={ln.status} /></td>
                  <td className="px-4 py-3">
                    <button type="button" onClick={() => handleOpen(ln)} className="btn-primary px-3 py-1 text-xs">
                      Open
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted">
        A Damaged item stays &quot;Damaged&quot; until set to Under Maintenance on Inventory (Screen 17).
      </p>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 15: Borrow Log (Active Loans and History)
// =========================================================================
export function TechBorrowLogPage() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 1 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const buildParams = (targetPage = page) => {
    const p = new URLSearchParams({ page: String(targetPage), page_size: "15" });
    if (q.trim()) p.set("q", q.trim());
    if (statusFilter !== "All") p.set("status", statusFilter);
    if (fromDate) p.set("from", fromDate);
    if (toDate) p.set("to", toDate);
    return p;
  };

  const load = useCallback((targetPage = page) => {
    setLoading(true);
    setError("");
    apiRequest(`/api/borrow-log?${buildParams(targetPage).toString()}`)
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [q, statusFilter, fromDate, toDate, page]);

  useEffect(() => {
    load(page);
  }, [page]);

  const handleExport = async () => {
    setError("");
    try {
      await downloadCsv(`/api/borrow-log/export?${buildParams(1).toString()}`, "usi_bs_borrow_log.csv");
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <AppShell title="Borrow Log (Active Loans and History)" screenNumber={15}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          load(1);
        }}
        className="mb-4 flex flex-wrap items-center gap-3"
      >
        <input
          type="text"
          className="input-field max-w-xs flex-1"
          placeholder="Search student, item or serial ID..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select className="input-field w-40" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="All">Status: All</option>
          <option value="On loan">On loan</option>
          <option value="Issued">Issued</option>
          <option value="Overdue">Overdue</option>
          <option value="Returned">Returned</option>
          <option value="Returned late">Returned late</option>
        </select>
        <input type="date" className="input-field w-40" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        <input type="date" className="input-field w-40" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        <button type="submit" className="btn-primary">Search</button>
        <button type="button" onClick={handleExport} className="btn-secondary ml-auto">
          Export CSV
        </button>
      </form>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}

      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-3 py-3 font-semibold">Loan</th>
              <th className="px-3 py-3 font-semibold">Borrower</th>
              <th className="px-3 py-3 font-semibold">Item</th>
              <th className="px-3 py-3 font-semibold">Serial</th>
              <th className="px-3 py-3 font-semibold">Borrowed</th>
              <th className="px-3 py-3 font-semibold">Due</th>
              <th className="px-3 py-3 font-semibold">Returned</th>
              <th className="px-3 py-3 font-semibold">Status</th>
              <th className="px-3 py-3 font-semibold">Handled by</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={9} className="px-4 py-6 text-center text-muted">Loading borrow log...</td></tr>
            ) : data.items.length === 0 ? (
              <tr><td colSpan={9} className="px-4 py-6 text-center text-muted">No matching borrow records.</td></tr>
            ) : (
              data.items.map((ln) => (
                <tr
                  key={ln.id}
                  onClick={() => navigate(`/tech/loans/${ln.id}`)}
                  className="cursor-pointer hover:bg-blue-50/60"
                >
                  <td className="px-3 py-3 font-mono text-xs font-semibold text-steel">{ln.code}</td>
                  <td className="px-3 py-3 font-medium">{ln.borrower_name} ({ln.borrower_university_id})</td>
                  <td className="px-3 py-3">{ln.item_name}</td>
                  <td className="px-3 py-3 font-mono text-xs">{ln.serial_id || "—"}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{ln.borrowed_at}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{ln.due_date || "—"}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{ln.returned_at || "—"}</td>
                  <td className="px-3 py-3"><StatusPill status={ln.status} /></td>
                  <td className="px-3 py-3 text-muted">{ln.handled_by}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="mt-4 flex items-center justify-between text-xs text-muted">
        <span>Selecting a row opens Loan Details (Screen 16). Page {data.page} of {data.total_pages} ({data.total} total)</span>
        <div className="flex gap-2">
          <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="btn-secondary px-3 py-1 text-xs">‹ Prev</button>
          <button type="button" disabled={page >= data.total_pages} onClick={() => setPage((p) => p + 1)} className="btn-secondary px-3 py-1 text-xs">Next ›</button>
        </div>
      </div>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 19: Alerts (New Requests, Overdue and Low Stock — Tech Only!)
// =========================================================================
export function TechAlertsPage() {
  const { setBadgeCount } = useAuth();
  const [data, setData] = useState(null);
  const [info, setInfo] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    apiRequest("/api/alerts")
      .then((res) => {
        setData(res);
        setBadgeCount(res.total_open_alerts || 0);
      })
      .catch((err) => setError(err.message));
  }, [setBadgeCount]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRemind = async (loanId) => {
    setError("");
    setInfo("");
    try {
      const res = await apiRequest(`/api/alerts/overdue/${loanId}/remind`, { method: "POST" });
      setInfo(res.message);
    } catch (err) {
      setError(err.message);
      load();
    }
  };

  return (
    <AppShell title="Alerts (New Requests, Overdue and Low Stock)" screenNumber={19}>
      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      {info && <div className="mb-4 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{info}</div>}

      {!data ? (
        <div className="card p-6 text-sm text-muted">Loading operational alerts...</div>
      ) : (
        <div className="space-y-6">
          {/* 1. New requests */}
          <div>
            <h2 className="mb-2 text-base font-bold text-navy">New requests</h2>
            <div className="card flex flex-wrap items-center justify-between gap-4 border-2 border-steel p-4">
              <div className="flex items-center gap-3">
                <StatusPill status="New" />
                <span className="text-sm font-bold text-navy">
                  {data.new_requests.total > 0
                    ? `You have ${data.new_requests.total} new pending requests (${data.new_requests.borrow_issue_count} borrow/issue, ${data.new_requests.quota_count} course quota) waiting for review.`
                    : "No new pending requests."}
                </span>
              </div>
              <Link to="/tech/requests" className="btn-primary text-xs">
                Open Requests Queue
              </Link>
            </div>
          </div>

          {/* 2. Overdue loans */}
          <div>
            <h2 className="mb-2 text-base font-bold text-navy">Overdue loans</h2>
            <div className="card overflow-x-auto">
              <table className="min-w-full divide-y divide-line text-sm">
                <thead className="bg-steel text-left text-white">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Borrower</th>
                    <th className="px-4 py-3 font-semibold">Item</th>
                    <th className="px-4 py-3 font-semibold">Due</th>
                    <th className="px-4 py-3 font-semibold">Days late</th>
                    <th className="px-4 py-3 font-semibold">Loan</th>
                    <th className="px-4 py-3 font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line bg-white">
                  {data.overdue_loans.length === 0 ? (
                    <tr><td colSpan={6} className="px-4 py-5 text-center text-muted">No overdue loans.</td></tr>
                  ) : (
                    data.overdue_loans.map((o) => (
                      <tr key={o.loan_id} className="hover:bg-red-50/40">
                        <td className="px-4 py-3 font-medium">{o.borrower_name} ({o.borrower_university_id})</td>
                        <td className="px-4 py-3">{o.item_name} {o.serial_id || ""}</td>
                        <td className="px-4 py-3">{o.due_date}</td>
                        <td className="px-4 py-3 font-bold text-red-700">{o.days_late}</td>
                        <td className="px-4 py-3 font-mono text-xs text-steel">{o.loan_code}</td>
                        <td className="px-4 py-3">
                          <div className="flex flex-wrap gap-2">
                            <button type="button" onClick={() => handleRemind(o.loan_id)} className="btn-primary px-3 py-1 text-xs">
                              Send reminder
                            </button>
                            <Link to={`/tech/loans/${o.loan_id}`} className="btn-secondary px-3 py-1 text-xs">
                              Open loan
                            </Link>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* 3. Low-stock items */}
          <div>
            <h2 className="mb-2 text-base font-bold text-navy">Low-stock items</h2>
            <div className="card overflow-x-auto">
              <table className="min-w-full divide-y divide-line text-sm">
                <thead className="bg-steel text-left text-white">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Item</th>
                    <th className="px-4 py-3 font-semibold">Available / Qty</th>
                    <th className="px-4 py-3 font-semibold">Min. threshold</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line bg-white">
                  {data.low_stock_items.length === 0 ? (
                    <tr><td colSpan={5} className="px-4 py-5 text-center text-muted">No low-stock items.</td></tr>
                  ) : (
                    data.low_stock_items.map((it) => (
                      <tr key={it.item_id} className="hover:bg-blue-50/40">
                        <td className="px-4 py-3 font-medium">
                          {it.name} (<span className="capitalize">{it.type}</span>)
                        </td>
                        <td className="px-4 py-3 font-bold text-navy">{it.available}</td>
                        <td className="px-4 py-3">{it.min_threshold}</td>
                        <td className="px-4 py-3"><StatusPill status="Low stock" /></td>
                        <td className="px-4 py-3">
                          <Link to={`/tech/inventory?restock=${it.item_id}`} className="btn-success px-3 py-1 text-xs">
                            Restock
                          </Link>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
