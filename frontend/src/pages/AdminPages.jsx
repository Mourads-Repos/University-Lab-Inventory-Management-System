import React, { useEffect, useState, useCallback } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import AppShell from "../components/AppShell";
import StatusPill from "../components/StatusPill";
import Modal from "../components/Modal";
import { apiRequest, downloadCsv } from "../api/client";

// =========================================================================
// SCREEN 26: Admin: User Management (+ Import Roster CSV modal)
// =========================================================================
export function AdminUsersPage() {
  const location = useLocation();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("All");
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [info, setInfo] = useState(location.state?.info || "");

  // Import Roster modal state
  const [importOpen, setImportOpen] = useState(false);
  const [preview, setPreview] = useState(null);
  const [createAccounts, setCreateAccounts] = useState(true);

  // Email Outbox modal state (for verifying SMTP delivery & local dev credentials)
  const [outboxOpen, setOutboxOpen] = useState(false);
  const [outboxData, setOutboxData] = useState(null);

  const load = useCallback((search = q, r = role) => {
    setLoading(true);
    setError("");
    const p = new URLSearchParams();
    if (search.trim()) p.set("q", search.trim());
    if (r !== "All") p.set("role", r);
    apiRequest(`/api/admin/users?${p.toString()}`)
      .then((res) => setUsers(res.items || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [q, role]);

  const openOutbox = async () => {
    setOutboxOpen(true);
    try {
      setOutboxData(await apiRequest("/api/admin/email-outbox"));
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load("", "All");
  }, []);

  const handleToggleStatus = async (u) => {
    setError("");
    setInfo("");
    const nextStatus = u.status === "Active" ? "Inactive" : "Active";
    try {
      const res = await apiRequest(`/api/admin/users/${u.id}/status`, {
        method: "PUT",
        body: { status: nextStatus },
      });
      setInfo(res.message);
      load(q, role);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleResetPassword = async (u) => {
    setError("");
    setInfo("");
    try {
      const res = await apiRequest(`/api/admin/users/${u.id}/reset-password`, { method: "POST" });
      setInfo(res.message);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCsvPreview = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError("");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await apiRequest("/api/admin/users/import-roster/preview", { method: "POST", body: fd });
      setPreview(res);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleConfirmImport = async () => {
    if (!preview?.valid_rows?.length) return;
    setError("");
    try {
      const res = await apiRequest("/api/admin/users/import-roster/confirm", {
        method: "POST",
        body: { rows: preview.valid_rows, create_accounts: createAccounts },
      });
      setInfo(res.message);
      setImportOpen(false);
      setPreview(null);
      load(q, role);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <AppShell title="Admin: User Management" screenNumber={26}>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          type="text"
          className="input-field max-w-md flex-1"
          placeholder="Search users..."
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            load(e.target.value, role);
          }}
        />
        <select
          className="input-field w-44"
          value={role}
          onChange={(e) => {
            setRole(e.target.value);
            load(q, e.target.value);
          }}
        >
          <option value="All">Role: All</option>
          <option value="Student">Student</option>
          <option value="Instructor">Instructor</option>
          <option value="Technician">Technician</option>
          <option value="Administrator">Administrator</option>
        </select>
        <div className="ml-auto flex flex-wrap gap-2">
          <button type="button" onClick={openOutbox} className="btn-secondary">
            Email outbox
          </button>
          <button type="button" onClick={() => setImportOpen(true)} className="btn-secondary">
            Import roster
          </button>
          <Link to="/admin/users/new" className="btn-primary">
            + Create account
          </Link>
        </div>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      {info && <div className="mb-4 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{info}</div>}

      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Name</th>
              <th className="px-4 py-3 font-semibold">Email</th>
              <th className="px-4 py-3 font-semibold">Role</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-muted">Loading users...</td></tr>
            ) : users.length === 0 ? (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-muted">No users match your search.</td></tr>
            ) : (
              users.map((u) => (
              <tr key={u.id} className="hover:bg-blue-50/40">
                <td className="px-4 py-3 font-medium text-ink">
                  {u.full_name}
                  <div className="font-mono text-xs text-muted">{u.university_id}</div>
                </td>
                <td className="px-4 py-3">{u.email}</td>
                <td className="px-4 py-3">{u.role}</td>
                <td className="px-4 py-3"><StatusPill status={u.status} /></td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
                    <Link to={`/admin/users/${u.id}/edit`} className="text-steel hover:underline">Edit</Link>
                    <span className="text-line">|</span>
                    <button type="button" onClick={() => handleToggleStatus(u)} className="text-steel hover:underline">
                      {u.status === "Active" ? "Deactivate" : "Activate"}
                    </button>
                    <span className="text-line">|</span>
                    <button type="button" onClick={() => handleResetPassword(u)} className="text-steel hover:underline">
                      Reset password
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
        Create account opens Screen 27. Reset password automatically emails a new temporary password. Accounts with
        active loans or approved requests cannot be deactivated until all items are returned.
      </p>

      <Modal open={importOpen} title="Import University Roster (CSV)" onClose={() => { setImportOpen(false); setPreview(null); }}>
        <div className="space-y-4 text-sm">
          <p className="text-muted">
            Upload a UTF-8 CSV with columns: <code>university_id, full_name, university_email, role</code>.
          </p>
          <input type="file" accept=".csv" onChange={handleCsvPreview} className="text-sm" />

          {preview && (
            <div className="space-y-3 rounded-md border border-line bg-canvas p-3">
              <div className="flex gap-4 text-xs font-semibold">
                <span className="text-emerald-700">Valid rows: {preview.valid_count}</span>
                <span className="text-red-700">Errors: {preview.error_count}</span>
              </div>
              {preview.errors.length > 0 && (
                <ul className="max-h-28 list-disc overflow-y-auto pl-5 text-xs text-red-700">
                  {preview.errors.map((e, i) => (
                    <li key={i}>Row {e.row}: {e.errors.join(", ")}</li>
                  ))}
                </ul>
              )}
              <label className="flex items-center gap-2 text-xs font-medium">
                <input
                  type="checkbox"
                  checked={createAccounts}
                  onChange={(e) => setCreateAccounts(e.target.checked)}
                  className="h-4 w-4 accent-steel"
                />
                <span>Create accounts for all valid rows (automatically emails temporary passwords)</span>
              </label>
            </div>
          )}

          <div className="flex gap-3">
            <button type="button" disabled={!preview?.valid_count} onClick={handleConfirmImport} className="btn-primary">
              Confirm import
            </button>
            <button type="button" onClick={() => { setImportOpen(false); setPreview(null); }} className="btn-secondary">
              Cancel
            </button>
          </div>
        </div>
      </Modal>

      <Modal open={outboxOpen} title="Email Delivery Status & Recent Outbox" onClose={() => setOutboxOpen(false)}>
        {!outboxData ? (
          <p className="text-sm text-muted">Loading email outbox...</p>
        ) : (
          <div className="space-y-4 text-sm">
            <div className={`rounded-md border p-3 text-xs ${outboxData.smtp_configured ? "border-emerald-200 bg-emerald-50 text-emerald-900" : "border-amber-200 bg-amber-50 text-amber-900"}`}>
              {outboxData.smtp_configured ? (
                <>
                  <strong>Real SMTP active:</strong> {outboxData.smtp_host}:{outboxData.smtp_port} (From: {outboxData.smtp_from})
                </>
              ) : (
                <>
                  <strong>Local Dev Outbox mode:</strong> <code>SMTP_HOST</code> is not set in <code>backend/.env</code>. Emails are captured here and printed to the backend console. Set <code>SMTP_HOST</code>, <code>SMTP_USER</code>, and <code>SMTP_PASSWORD</code> in <code>backend/.env</code> and restart Uvicorn to deliver real emails.
                </>
              )}
            </div>
            {outboxData.items.length === 0 ? (
              <p className="text-center text-muted">No emails sent yet in this server session.</p>
            ) : (
              <div className="max-h-72 space-y-2 overflow-y-auto">
                {outboxData.items.map((m, idx) => (
                  <div key={idx} className="rounded border border-line bg-canvas p-3 text-xs">
                    <div className="flex items-center justify-between gap-2 font-semibold text-navy">
                      <span>To: {m.to}</span>
                      <span className={m.status === "sent" ? "text-emerald-700" : m.status === "failed" ? "text-red-700" : "text-amber-700"}>
                        {m.status}
                      </span>
                    </div>
                    <div className="mt-0.5 font-medium text-ink">{m.subject}</div>
                    <pre className="mt-1 whitespace-pre-wrap font-sans text-muted">{m.body}</pre>
                    {m.error && <div className="mt-1 text-red-700">Error: {m.error}</div>}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 27: Admin: Create / Edit Account (Verify ID + Auto Temp Password)
// =========================================================================
export function AdminCreateEditUserPage() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();

  const [universityId, setUniversityId] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("Student");
  const [status, setStatus] = useState("Active");
  const [tempPassword, setTempPassword] = useState("");
  const [verifyMsg, setVerifyMsg] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const regenPwd = () => {
    apiRequest("/api/admin/users/generate-password").then((r) => setTempPassword(r.temp_password));
  };

  useEffect(() => {
    if (isEdit) {
      apiRequest(`/api/admin/users/${id}`)
        .then((u) => {
          setUniversityId(u.university_id);
          setFullName(u.full_name);
          setEmail(u.email);
          setRole(u.role);
          setStatus(u.status);
        })
        .catch((err) => setError(err.message));
    } else {
      regenPwd();
    }
  }, [id, isEdit]);

  const handleVerify = async () => {
    setVerifyMsg("");
    setError("");
    if (!universityId.trim()) return;
    try {
      const res = await apiRequest(`/api/admin/university-records/verify?university_id=${encodeURIComponent(universityId.trim())}`);
      if (res.found) {
        setFullName(res.record.full_name);
        setEmail(res.record.email);
        setRole(res.record.role);
        setVerifyMsg("Matched in university records — name and email auto-filled.");
      } else {
        setVerifyMsg("ID not found in imported university records. Please enter Name and Email manually.");
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      let res;
      if (isEdit) {
        res = await apiRequest(`/api/admin/users/${id}`, {
          method: "PUT",
          body: { university_id: universityId.trim(), full_name: fullName.trim(), email: email.trim(), role, status },
        });
      } else {
        res = await apiRequest("/api/admin/users", {
          method: "POST",
          body: {
            university_id: universityId.trim(),
            full_name: fullName.trim(),
            email: email.trim(),
            role,
            status,
            temp_password: tempPassword,
          },
        });
      }
      navigate("/admin/users", { state: { info: res?.message || "Account saved." } });
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell title="Admin: Create / Edit Account" screenNumber={27}>
      <div className="mx-auto max-w-2xl card p-6 sm:p-8">
        <h1 className="text-lg font-bold text-navy">
          {isEdit ? "Edit user account" : "Create account (the only way accounts are created)"}
        </h1>
        {error && <div className="mt-4 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div>}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">University ID</label>
            <div className="flex gap-2">
              <input
                type="text"
                className="input-field flex-1"
                placeholder="e.g. 22-101097"
                value={universityId}
                onChange={(e) => setUniversityId(e.target.value)}
                required
              />
              <button type="button" onClick={handleVerify} className="btn-secondary shrink-0">
                Verify ID
              </button>
            </div>
            {verifyMsg && <p className="mt-1 text-xs font-medium text-steel">{verifyMsg}</p>}
          </div>

          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">Full name</label>
            <input type="text" className="input-field" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
          </div>

          <div>
            <label className="mb-1 block text-sm font-semibold text-navy">University email</label>
            <input type="email" className="input-field" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Role</label>
              <select className="input-field" value={role} onChange={(e) => setRole(e.target.value)}>
                <option value="Student">Student</option>
                <option value="Instructor">Instructor</option>
                <option value="Technician">Technician</option>
                <option value="Administrator">Administrator</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Status</label>
              <select className="input-field" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="Active">Active</option>
                <option value="Inactive">Inactive</option>
              </select>
            </div>
          </div>

          {!isEdit && (
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Temporary password</label>
              <div className="flex gap-2">
                <input
                  type="text"
                  className="input-field flex-1 font-mono"
                  value={tempPassword}
                  onChange={(e) => setTempPassword(e.target.value)}
                  required
                />
                <button type="button" onClick={regenPwd} className="btn-secondary shrink-0">
                  Generate new
                </button>
              </div>
              <p className="mt-1 text-xs text-steel">
                The temporary password is automatically emailed to the user when the account is created. Changing it
                after login is optional (Screen 3).
              </p>
            </div>
          )}

          <div className="flex gap-3 pt-2">
            <button type="submit" disabled={submitting} className="btn-primary">
              {submitting ? "Saving..." : isEdit ? "Save changes" : "Create account"}
            </button>
            <Link to="/admin/users" className="btn-secondary">Cancel</Link>
          </div>
        </form>
      </div>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 28: Admin: Categories
// =========================================================================
export function AdminCategoriesPage() {
  const [cats, setCats] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState(null);
  const [modalMode, setModalMode] = useState(null); // add, rename, move
  const [catName, setCatName] = useState("");
  const [parentId, setParentId] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  const load = () => {
    setLoading(true);
    apiRequest("/api/categories")
      .then((res) => setCats(res.items || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const selected = cats.find((c) => c.id === selectedId);

  const buildTreeRows = (pid = null, depth = 0) => {
    return cats
      .filter((c) => c.parent_id === pid)
      .flatMap((c) => [{ ...c, depth }, ...buildTreeRows(c.id, depth + 1)]);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    try {
      if (modalMode === "add") {
        await apiRequest("/api/categories", {
          method: "POST",
          body: { name: catName.trim(), parent_id: parentId ? Number(parentId) : null },
        });
        setInfo("Category added.");
      } else if (modalMode === "rename" && selected) {
        await apiRequest(`/api/categories/${selected.id}`, { method: "PUT", body: { name: catName.trim() } });
        setInfo("Category renamed.");
      } else if (modalMode === "move" && selected) {
        await apiRequest(`/api/categories/${selected.id}`, {
          method: "PUT",
          body: { parent_id: parentId ? Number(parentId) : null, move_to_root: parentId === "" },
        });
        setInfo("Category moved.");
      }
      setModalMode(null);
      setCatName("");
      setParentId("");
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDelete = async () => {
    if (!selected) return;
    setError("");
    setInfo("");
    try {
      const res = await apiRequest(`/api/categories/${selected.id}`, { method: "DELETE" });
      setInfo(res.message);
      setSelectedId(null);
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const rows = buildTreeRows();

  return (
    <AppShell title="Admin: Categories" screenNumber={28}>
      <div className="mb-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => {
            setModalMode("add");
            setCatName("");
            setParentId(selected ? String(selected.id) : "");
          }}
          className="btn-primary"
        >
          + Add category
        </button>
        <button
          type="button"
          disabled={!selected}
          onClick={() => {
            setModalMode("rename");
            setCatName(selected.name);
          }}
          className="btn-secondary"
        >
          Rename
        </button>
        <button
          type="button"
          disabled={!selected}
          onClick={() => {
            setModalMode("move");
            setParentId(selected.parent_id ? String(selected.parent_id) : "");
          }}
          className="btn-secondary"
        >
          Move
        </button>
        <button type="button" disabled={!selected} onClick={handleDelete} className="btn-secondary text-red-700">
          Delete
        </button>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      {info && <div className="mb-4 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{info}</div>}

      <div className="grid gap-6 md:grid-cols-3">
        <div className="card p-5 md:col-span-2">
          <h2 className="mb-3 text-base font-bold text-navy">Category hierarchy</h2>
          <div className="divide-y divide-line">
            {loading ? (
              <p className="px-3 py-4 text-sm text-muted">Loading categories...</p>
            ) : rows.length === 0 ? (
              <p className="px-3 py-4 text-sm text-muted">No categories created yet.</p>
            ) : (
              rows.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setSelectedId(c.id)}
                className={`flex w-full items-center justify-between px-3 py-2.5 text-left text-sm transition ${
                  c.id === selectedId ? "bg-blue-100 font-bold text-navy" : "hover:bg-blue-50/40"
                }`}
                style={{ paddingLeft: `${12 + c.depth * 24}px` }}
              >
                <span>{c.depth === 0 ? "▾ " : "• "}{c.name}</span>
                <span className="text-xs text-muted">{c.item_count} items</span>
              </button>
            ))
            )}
          </div>
        </div>
        <div className="text-sm text-muted">
          <p>Select a category on the left to rename, move, or delete it.</p>
          <p className="mt-2">
            A category that still contains items cannot be deleted; move or reassign its items first.
          </p>
        </div>
      </div>

      <Modal open={!!modalMode} title={modalMode === "add" ? "Add Category" : modalMode === "rename" ? "Rename Category" : "Move Category"} onClose={() => setModalMode(null)}>
        <form onSubmit={handleSave} className="space-y-4">
          {modalMode !== "move" && (
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Category name</label>
              <input type="text" className="input-field" value={catName} onChange={(e) => setCatName(e.target.value)} required />
            </div>
          )}
          {modalMode !== "rename" && (
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Parent category</label>
              <select className="input-field" value={parentId} onChange={(e) => setParentId(e.target.value)}>
                <option value="">(Top-level category)</option>
                {cats
                  .filter((c) => modalMode !== "move" || c.id !== selected?.id)
                  .map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
          )}
          <div className="flex gap-3">
            <button type="submit" className="btn-primary">Save</button>
            <button type="button" onClick={() => setModalMode(null)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

// =========================================================================
// SCREEN 31: Admin: System Settings
// =========================================================================
export function AdminSettingsPage() {
  const [form, setForm] = useState(null);
  const [savedSnapshot, setSavedSnapshot] = useState(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  useEffect(() => {
    apiRequest("/api/admin/settings")
      .then((res) => {
        setForm(res);
        setSavedSnapshot(res);
      })
      .catch((err) => setError(err.message));
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    try {
      const res = await apiRequest("/api/admin/settings", {
        method: "PUT",
        body: {
          default_max_loan_days: Number(form.default_max_loan_days),
          pickup_hold_days: Number(form.pickup_hold_days),
          max_active_loans_and_approved: Number(form.max_active_loans_and_approved),
          reminder_before_due_days: Number(form.reminder_before_due_days),
          default_low_stock_threshold: Number(form.default_low_stock_threshold),
          overdue_reminder_interval_days: Number(form.overdue_reminder_interval_days),
          allow_profile_photo_upload: Boolean(form.allow_profile_photo_upload),
        },
      });
      setForm(res.settings);
      setSavedSnapshot(res.settings);
      setInfo(res.message);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <AppShell title="Admin: System Settings" screenNumber={31}>
      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}
      {info && <div className="mb-4 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{info}</div>}

      {!form ? (
        <div className="card p-6 text-sm text-muted">Loading settings...</div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <form onSubmit={handleSave} className="card space-y-4 p-6 lg:col-span-2">
            <h1 className="text-lg font-bold text-navy">Borrowing rules and alerts</h1>

            {[
              ["default_max_loan_days", "Default max loan period (days)"],
              ["pickup_hold_days", "Pick-up hold period (days)"],
              ["max_active_loans_and_approved", "Max active loans & approved requests / student"],
              ["reminder_before_due_days", "Reminder before due date (days)"],
              ["default_low_stock_threshold", "Default low-stock threshold (units)"],
              ["overdue_reminder_interval_days", "Overdue reminder every (days)"],
            ].map(([key, label]) => (
              <div key={key} className="flex flex-wrap items-center justify-between gap-3">
                <label className="text-sm font-semibold text-navy">{label}</label>
                <input
                  type="number"
                  min={1}
                  className="input-field w-32"
                  value={form[key]}
                  onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                  required
                />
              </div>
            ))}

            <label className="flex cursor-pointer items-center gap-2 pt-2 text-sm font-medium text-ink">
              <input
                type="checkbox"
                checked={form.allow_profile_photo_upload}
                onChange={(e) => setForm({ ...form, allow_profile_photo_upload: e.target.checked })}
                className="h-4 w-4 accent-steel"
              />
              <span>Allow users to upload profile photos</span>
            </label>

            <div className="flex gap-3 pt-2">
              <button type="submit" className="btn-primary">Save settings</button>
              <button type="button" onClick={() => setForm(savedSnapshot)} className="btn-secondary">Cancel</button>
            </div>
          </form>

          <div className="space-y-4 text-sm text-muted">
            <div className="card p-5">
              <p>
                The loan period configured here is used on Screens 5, 18, and 30; individual items can override it on
                Add / Edit Item.
              </p>
              <p className="mt-3 font-medium text-navy">
                Email delivery (temporary passwords, password resets, and alerts) is always active and cannot be
                disabled.
              </p>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}

// =========================================================================
// SCREEN 32: Admin: Audit Log (Immutable Read-Only + CSV)
// =========================================================================
export function AdminAuditLogPage() {
  const [userQ, setUserQ] = useState("");
  const [action, setAction] = useState("All");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [data, setData] = useState({ actions: [], items: [], total: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const buildParams = () => {
    const p = new URLSearchParams();
    if (userQ.trim()) p.set("user", userQ.trim());
    if (action !== "All") p.set("action", action);
    if (fromDate) p.set("from", fromDate);
    if (toDate) p.set("to", toDate);
    return p;
  };

  const load = useCallback(() => {
    setLoading(true);
    setError("");
    apiRequest(`/api/audit-log?${buildParams().toString()}`)
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [userQ, action, fromDate, toDate]);

  useEffect(() => {
    load();
  }, []);

  const handleExport = async () => {
    setError("");
    try {
      await downloadCsv(`/api/audit-log/export?${buildParams().toString()}`, "usi_bs_audit_log.csv");
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <AppShell title="Admin: Audit Log" screenNumber={32}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          load();
        }}
        className="mb-4 flex flex-wrap items-center gap-3"
      >
        <input
          type="text"
          className="input-field w-52"
          placeholder="User"
          value={userQ}
          onChange={(e) => setUserQ(e.target.value)}
        />
        <select className="input-field w-48" value={action} onChange={(e) => setAction(e.target.value)}>
          <option value="All">Action: All</option>
          {data.actions.map((a) => <option key={a} value={a}>{a}</option>)}
        </select>
        <input type="date" className="input-field w-40" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        <input type="date" className="input-field w-40" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        <button type="submit" className="btn-primary">Filter</button>
        <button type="button" onClick={handleExport} disabled={data.items.length === 0} className="btn-secondary ml-auto">
          Export CSV
        </button>
      </form>

      {error && <div className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</div>}

      <div className="card overflow-x-auto">
        <table className="min-w-full divide-y divide-line text-sm">
          <thead className="bg-steel text-left text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Time</th>
              <th className="px-4 py-3 font-semibold">User</th>
              <th className="px-4 py-3 font-semibold">Action</th>
              <th className="px-4 py-3 font-semibold">Target</th>
              <th className="px-4 py-3 font-semibold">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-white">
            {loading ? (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-muted">Loading audit log...</td></tr>
            ) : data.items.length === 0 ? (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-muted">No matching audit entries found.</td></tr>
            ) : (
              data.items.map((e) => (
                <tr key={e.id} className="hover:bg-blue-50/40">
                  <td className="px-4 py-3 whitespace-nowrap font-mono text-xs">{e.time}</td>
                  <td className="px-4 py-3 font-medium">{e.user}</td>
                  <td className="px-4 py-3">{e.action}</td>
                  <td className="px-4 py-3 font-mono text-xs">{e.target}</td>
                  <td className="px-4 py-3 text-muted">{e.details}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted">
        Every status, loan, stock, item, category, setting, and account change is recorded with who did it and when;
        entries are read-only and cannot be edited or deleted.
      </p>
    </AppShell>
  );
}
