import React, { useEffect, useState, useCallback } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import AppShell from "../components/AppShell";
import StatusPill from "../components/StatusPill";
import Modal from "../components/Modal";
import { apiRequest, todayLocalIso } from "../api/client";
import { useAuth } from "../context/AuthContext";

// =========================================================================
// SCREEN 4: Student Home / Catalog Search
// =========================================================================
export function StudentCatalogPage() {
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
      const res = await apiRequest(`/api/catalog?${params.toString()}`);
      setData(res);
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
    <AppShell title="Student Home / Catalog Search" screenNumber={4}>
      <form onSubmit={handleSearch} className="mb-5 flex flex-wrap items-center gap-3">
        <input
          type="text"
          className="input-field max-w-md flex-1"
          placeholder="Search by name, category or serial ID..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="input-field w-48"
          value={categoryId}
          onChange={(e) => setCategoryId(e.target.value)}
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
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
        <button type="submit" className="btn-primary">
          Search
        </button>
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
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-muted">Loading catalog...</td>
              </tr>
            ) : data.items.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-muted">No matching items found.</td>
              </tr>
            ) : (
              data.items.map((item) => (
                <tr key={item.id} className="hover:bg-blue-50/40">
                  <td className="px-4 py-3 font-medium text-ink">{item.name}</td>
                  <td className="px-4 py-3 text-muted">{item.category_name}</td>
                  <td className="px-4 py-3 capitalize">{item.type}</td>
                  <td className="px-4 py-3">
                    {item.type === "consumable" ? `${item.available} units` : `${item.available} / ${item.total}`}
                  </td>
                  <td className="px-4 py-3">
                    <StatusPill status={item.status_label} />
                  </td>
                  <td className="px-4 py-3">
                    <Link
                      to={
                        item.type === "consumable"
                          ? `/student/items/${item.id}/issue`
                          : `/student/items/${item.id}/borrow`
                      }
                      className="font-semibold text-steel hover:underline"
                    >
                      View
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm text-muted">
        <span>
          Page {data.page} of {data.total_pages} ({data.total} items)
        </span>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="btn-secondary px-3 py-1 text-xs"
          >
            ‹ Prev
          </button>
          <button
            type="button"
            disabled={page >= data.total_pages}
            onClick={() => setPage((p) => p + 1)}
            className="btn-secondary px-3 py-1 text-xs"
          >
            Next ›
          </button>
        </div>
      </div>
      <p className="mt-3 text-xs text-muted">
        View opens Item Details (Screen 5 for reusable equipment; Screen 6 for consumables). Equipment units with the same
        name and category are grouped into one row.
      </p>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 5 (Equipment Borrow) & SCREEN 6 (Consumable Issue)
// =========================================================================
export function StudentItemRequestPage({ mode }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const isConsumable = mode === "issue";

  const [item, setItem] = useState(null);
  const [quantity, setQuantity] = useState(1);
  const [pickupDate, setPickupDate] = useState(() => todayLocalIso(0));
  const [returnDate, setReturnDate] = useState("");
  const [coursePurpose, setCoursePurpose] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiRequest(`/api/catalog/${id}`)
      .then((res) => {
        setItem(res);
        if (res.type === "consumable" && !isConsumable) {
          navigate(`/student/items/${id}/issue`, { replace: true });
        } else if (res.type === "equipment" && isConsumable) {
          navigate(`/student/items/${id}/borrow`, { replace: true });
        }
        if (res.type === "equipment") {
          setReturnDate(todayLocalIso(Math.min(res.effective_max_loan_days || 7, 7)));
        }
      })
      .catch((err) => setError(err.message));
  }, [id, isConsumable, navigate]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await apiRequest("/api/requests", {
        method: "POST",
        body: {
          item_id: Number(id),
          quantity: Number(quantity),
          pickup_date: pickupDate,
          return_date: isConsumable ? null : returnDate,
          course_purpose: coursePurpose.trim(),
        },
      });
      navigate("/student/requests");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      title={
        isConsumable
          ? "Item Details and Issue Request (Consumable)"
          : "Item Details and Borrow Request (Equipment)"
      }
      screenNumber={isConsumable ? 6 : 5}
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2.5 text-sm text-red-800">{error}</div>
      )}

      {!item ? (
        <div className="card p-6 text-sm text-muted">Loading item details...</div>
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
                Category: <strong>{item.category_name}</strong> · Type:{" "}
                <strong className="capitalize">{item.type}</strong>
              </p>
              <div className="flex items-center gap-3 text-sm">
                <span>
                  Available:{" "}
                  <strong>
                    {isConsumable ? `${item.available} units` : `${item.available} of ${item.total}`}
                  </strong>
                </span>
                <StatusPill status={item.status_label} />
              </div>
              {isConsumable ? (
                <p className="text-sm text-muted">
                  Issue type: Consumable — issued permanently, no return date required.
                </p>
              ) : (
                <p className="text-sm text-muted">
                  Max loan period: {item.effective_max_loan_days} days
                </p>
              )}
              {item.description && <p className="text-sm text-muted">{item.description}</p>}
            </div>
          </div>

          <hr className="my-6 border-line" />

          <form onSubmit={handleSubmit} className="max-w-2xl space-y-4">
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-sm font-semibold text-navy">Quantity</label>
                <input
                  type="number"
                  min={1}
                  max={Math.max(1, item.available)}
                  className="input-field"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-sm font-semibold text-navy">Pickup date</label>
                <input
                  type="date"
                  className="input-field"
                  value={pickupDate}
                  onChange={(e) => setPickupDate(e.target.value)}
                  required
                />
              </div>
              {!isConsumable && (
                <div>
                  <label className="mb-1 block text-sm font-semibold text-navy">Return date</label>
                  <input
                    type="date"
                    className="input-field"
                    value={returnDate}
                    onChange={(e) => setReturnDate(e.target.value)}
                    required
                  />
                </div>
              )}
            </div>

            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Course / purpose</label>
              <input
                type="text"
                className="input-field"
                placeholder="e.g. CSE 211 lab project"
                value={coursePurpose}
                onChange={(e) => setCoursePurpose(e.target.value)}
                required
              />
            </div>

            <p className="text-xs text-muted">
              {isConsumable
                ? "Requests for more than available stock are rejected. Consumables are issued permanently (no return date)."
                : "Requests for more than available stock or exceeding the max loan period / active loans limit are rejected."}
            </p>

            <div className="flex flex-wrap gap-3 pt-1">
              <button type="submit" disabled={submitting || item.available === 0} className="btn-primary">
                {submitting
                  ? "Submitting..."
                  : isConsumable
                  ? "Submit issue request"
                  : "Submit borrow request"}
              </button>
              <Link to="/student/catalog" className="btn-secondary">
                Back to catalog
              </Link>
            </div>
          </form>
        </div>
      )}
    </AppShell>
  );
}

// =========================================================================
// SCREEN 7: My Loans (Student)
// =========================================================================
export function StudentLoansPage() {
  const [loans, setLoans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest("/api/loans/mine")
      .then((res) => setLoans(res.items || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell title="My Loans" screenNumber={7}>
      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Item</th>
              <th className="px-4 py-3 font-semibold">Serial ID</th>
              <th className="px-4 py-3 font-semibold">Borrowed</th>
              <th className="px-4 py-3 font-semibold">Due</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">Loading loans...</td></tr>
            ) : loans.length === 0 ? (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-muted">You have no active loans.</td></tr>
            ) : (
              loans.map((ln) => (
                <tr key={ln.id} className={ln.status === "Overdue" ? "bg-red-50/60" : "hover:bg-blue-50/40"}>
                  <td className="px-4 py-3 font-medium text-ink">{ln.item_name}</td>
                  <td className="px-4 py-3 font-mono text-xs">{ln.serial_id || "—"}</td>
                  <td className="px-4 py-3">{ln.borrowed_at}</td>
                  <td className="px-4 py-3">{ln.due_date || "—"}</td>
                  <td className="px-4 py-3"><StatusPill status={ln.display_status} /></td>
                  <td className="px-4 py-3">
                    <Link to={`/student/loans/${ln.id}`} className="font-semibold text-steel hover:underline">
                      Details
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-xs text-muted">
        Overdue loans are highlighted in red. Returns are processed by a lab technician at the stockroom desk. Pending,
        approved, and rejected requests appear under{" "}
        <Link to="/student/requests" className="text-steel underline">My Requests (Screen 9)</Link>.
      </p>
    </AppShell>
  );
}

// =========================================================================
// SHARED LOAN DETAILS COMPONENT (Screen 8 Student & Screen 16 Technician)
// =========================================================================
export function LoanDetailsView({ isTechnician = false }) {
  const { id } = useParams();
  const [loan, setLoan] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest(`/api/loans/${id}`).then(setLoan).catch((err) => setError(err.message));
  }, [id]);

  const backTo = isTechnician ? "/tech/borrow-log" : "/student/loans";
  const backLabel = isTechnician ? "Back to Borrow Log" : "Back to My Loans";

  return (
    <AppShell title="Loan Details" screenNumber={isTechnician ? 16 : 8}>
      {error ? (
        <div className="space-y-4">
          <div className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>
          <Link to={backTo} className="btn-secondary">{backLabel}</Link>
        </div>
      ) : !loan ? (
        <div className="card p-6 text-sm text-muted">Loading loan details...</div>
      ) : (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-bold text-navy">
              Loan {loan.code} — {loan.item_name}
            </h1>
            <StatusPill status={loan.display_status} />
          </div>

          <div className="grid gap-6 md:grid-cols-2">
            <div className="card p-6">
              <h2 className="mb-4 text-base font-bold text-navy">Loan information</h2>
              <dl className="space-y-3 text-sm">
                <div className="flex justify-between gap-2">
                  <dt className="font-semibold text-muted">Borrower</dt>
                  <dd className="text-ink">{loan.borrower_name} ({loan.borrower_university_id})</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="font-semibold text-muted">Item / serial</dt>
                  <dd className="text-ink">{loan.item_name}{loan.serial_id ? ` · ${loan.serial_id}` : ""}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="font-semibold text-muted">Quantity</dt>
                  <dd className="text-ink">{loan.quantity}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="font-semibold text-muted">Borrowed</dt>
                  <dd className="text-ink">{loan.borrowed_at}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="font-semibold text-muted">Due date</dt>
                  <dd className="text-ink">{loan.due_date || "— (Consumable)"}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="font-semibold text-muted">Checked out by</dt>
                  <dd className="text-ink">{loan.handled_by}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="font-semibold text-muted">Condition</dt>
                  <dd className="text-ink">{loan.return_condition || "Good (at check-out)"}</dd>
                </div>
                {loan.inspection_notes && (
                  <div className="flex justify-between gap-2">
                    <dt className="font-semibold text-muted">Inspection notes</dt>
                    <dd className="text-right text-ink">{loan.inspection_notes}</dd>
                  </div>
                )}
              </dl>
            </div>

            <div className="card p-6">
              <h2 className="mb-4 text-base font-bold text-navy">Progress</h2>
              <ol className="relative ml-3 space-y-5 border-l-2 border-line pl-6">
                {(loan.timeline || []).map((step, i) => (
                  <li key={i} className="relative">
                    <span
                      className={`absolute -left-[33px] top-0.5 h-4 w-4 rounded-full border-2 ${
                        step.done ? "border-emerald-700 bg-emerald-700" : "border-line bg-white"
                      }`}
                    />
                    <div className="flex items-center justify-between text-sm">
                      <span className="font-bold text-navy">{step.label}</span>
                      <span className="text-muted">{step.date}</span>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <Link to={backTo} className="btn-secondary">{backLabel}</Link>
            <span className="text-xs text-muted">
              {isTechnician
                ? "Technicians open this page from Borrow Log (Screen 15) or Alerts (Screen 19)."
                : "Students can view only their own loans."}
            </span>
          </div>
        </div>
      )}
    </AppShell>
  );
}

// =========================================================================
// SCREEN 9: My Requests (Student)
// =========================================================================
export function StudentRequestsPage() {
  const [requests, setRequests] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    setError("");
    apiRequest("/api/requests/mine")
      .then((res) => setRequests(res.items || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleCancel = async (reqId) => {
    setError("");
    try {
      await apiRequest(`/api/requests/${reqId}/cancel`, { method: "POST" });
      load();
    } catch (err) {
      setError(err.message);
      load();
    }
  };

  return (
    <AppShell title="My Requests" screenNumber={9}>
      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Request</th>
              <th className="px-4 py-3 font-semibold">Item</th>
              <th className="px-4 py-3 font-semibold">Type</th>
              <th className="px-4 py-3 font-semibold">Qty</th>
              <th className="px-4 py-3 font-semibold">Pickup</th>
              <th className="px-4 py-3 font-semibold">Return</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 font-semibold">Note</th>
              <th className="px-4 py-3 font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={9} className="px-4 py-6 text-center text-muted">Loading requests...</td></tr>
            ) : requests.length === 0 ? (
              <tr><td colSpan={9} className="px-4 py-6 text-center text-muted">No requests yet.</td></tr>
            ) : (
              requests.map((r) => (
                <tr key={r.id} className="hover:bg-blue-50/40">
                  <td className="px-4 py-3 font-mono text-xs font-semibold">{r.code}</td>
                  <td className="px-4 py-3 font-medium text-ink">{r.item_name}</td>
                  <td className="px-4 py-3">{r.type_label}</td>
                  <td className="px-4 py-3">{r.quantity}</td>
                  <td className="px-4 py-3">{r.pickup_date}</td>
                  <td className="px-4 py-3">{r.return_date || "— (Consumable)"}</td>
                  <td className="px-4 py-3">
                    <StatusPill status={r.status === "Pending" ? "Pending approval" : r.status} />
                  </td>
                  <td className="px-4 py-3 text-muted">{r.note}</td>
                  <td className="px-4 py-3">
                    {r.status === "Pending" ? (
                      <button
                        type="button"
                        onClick={() => handleCancel(r.id)}
                        className="font-semibold text-red-700 hover:underline"
                      >
                        Cancel
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setSelected(r)}
                        className="font-semibold text-steel hover:underline"
                      >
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

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-muted">
          A pending request can be cancelled until a technician decides on it. Rejections always show the technician&apos;s reason.
        </p>
        <Link to="/student/catalog" className="btn-secondary">
          New request (Catalog)
        </Link>
      </div>

      <Modal open={!!selected} title={selected ? `Request ${selected.code} Details` : ""} onClose={() => setSelected(null)}>
        {selected && (
          <div className="space-y-3 text-sm">
            <div className="flex justify-between"><span className="font-semibold text-muted">Item:</span><span>{selected.item_name} × {selected.quantity}</span></div>
            <div className="flex justify-between"><span className="font-semibold text-muted">Status:</span><StatusPill status={selected.status} /></div>
            <div className="flex justify-between"><span className="font-semibold text-muted">Pickup date:</span><span>{selected.pickup_date}</span></div>
            <div className="flex justify-between"><span className="font-semibold text-muted">Return date:</span><span>{selected.return_date || "— (Consumable)"}</span></div>
            <div className="flex justify-between"><span className="font-semibold text-muted">Purpose:</span><span>{selected.course_purpose}</span></div>
            {selected.status === "Approved" && (
              <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-emerald-900">
                Collect at the stockroom desk. Hold expires on <strong>{selected.hold_expires_at}</strong>.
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

// =========================================================================
// SHARED NOTIFICATIONS COMPONENT (Screen 10 Student & Screen 25 Instructor)
// =========================================================================
export function NotificationsView({ isInstructor = false }) {
  const { setBadgeCount } = useAuth();
  const navigate = useNavigate();
  const [filter, setFilter] = useState("all");
  const [items, setItems] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async (f = filter) => {
    setLoading(true);
    setError("");
    try {
      const res = await apiRequest(`/api/notifications?filter=${f}`);
      setItems(res.items || []);
      const unread = res.unread_count || 0;
      setUnreadCount(unread);
      setBadgeCount(unread);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [filter, setBadgeCount]);

  useEffect(() => {
    load(filter);
  }, [filter, load]);

  const handleMarkAll = async () => {
    try {
      await apiRequest("/api/notifications/read-all", { method: "PUT" });
      load(filter);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleOpen = async (n) => {
    if (!n.is_read) {
      await apiRequest(`/api/notifications/${n.id}/read`, { method: "PUT" });
      setBadgeCount((c) => Math.max(0, c - 1));
    }
    if (isInstructor) {
      navigate("/instructor/quotas");
    } else if (n.related_type === "loan" && n.related_id) {
      navigate(`/student/loans/${n.related_id}`);
    } else {
      navigate("/student/requests");
    }
  };

  return (
    <AppShell
      title={isInstructor ? "Instructor Notifications" : "Student Notifications"}
      screenNumber={isInstructor ? 25 : 10}
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setFilter("all")}
            className={filter === "all" ? "btn-primary text-xs" : "btn-secondary text-xs"}
          >
            All
          </button>
          <button
            type="button"
            onClick={() => setFilter("unread")}
            className={filter === "unread" ? "btn-primary text-xs" : "btn-secondary text-xs"}
          >
            Unread ({unreadCount})
          </button>
        </div>
        <button
          type="button"
          onClick={handleMarkAll}
          disabled={unreadCount === 0}
          className="btn-secondary text-xs"
        >
          Mark all as read
        </button>
      </div>

      <div className="space-y-3">
        {loading ? (
          <div className="card p-6 text-center text-sm text-muted">Loading notifications...</div>
        ) : items.length === 0 ? (
          <div className="card p-6 text-center text-sm text-muted">
            {filter === "unread" ? "No unread notifications." : "You have no notifications yet."}
          </div>
        ) : (
          items.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => handleOpen(n)}
              className="card flex w-full items-center justify-between gap-4 p-4 text-left transition hover:border-steel"
            >
              <div className="flex items-start gap-3">
                <span
                  className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${
                    n.is_read ? "bg-transparent" : "bg-steel"
                  }`}
                />
                <div>
                  <div className={`text-sm ${n.is_read ? "text-ink" : "font-bold text-navy"}`}>
                    {n.message}
                  </div>
                </div>
              </div>
              <span className="shrink-0 text-xs text-muted">{n.created_at.slice(0, 16).replace("T", " ")}</span>
            </button>
          ))
        )}
      </div>

      <p className="mt-4 text-xs text-muted">
        Notifications are also sent automatically by email. Selecting a notification opens{" "}
        {isInstructor ? "My Course Quotas (Screen 24)." : "Loan Details (Screen 8) or My Requests (Screen 9)."}
      </p>
    </AppShell>
  );
}
