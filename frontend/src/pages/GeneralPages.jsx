import React, { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import AppShell from "../components/AppShell";
import { apiRequest } from "../api/client";
import { landingRouteForRole, useAuth } from "../context/AuthContext";

// =========================================================================
// SCREEN 1: Login
// =========================================================================
export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (user) navigate(landingRouteForRole(user.role), { replace: true });
  }, [user, navigate]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (!email.trim() || !password) {
      setError("Please enter both your university email and password.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await login(email.trim(), password);
      navigate(res.landing_route, { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas">
      <header className="bg-navy px-4 py-3 text-white shadow">
        <div className="mx-auto flex max-w-5xl items-center justify-between">
          <span className="text-lg font-bold">USI-BS — Login</span>
          <span className="text-xs text-blue-200">Screen 1</span>
        </div>
      </header>
      <div className="mx-auto max-w-md px-4 py-12">
        <div className="card p-6 sm:p-8">
          <h1 className="text-xl font-bold text-navy">Sign in to USI-BS</h1>
          <p className="mt-1 text-sm text-muted">
            University Stockroom Inventory and Borrowing System
          </p>

          {error && (
            <div className="mt-4 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">University email</label>
              <input
                type="email"
                className="input-field"
                placeholder="name@university.edu"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Password</label>
              <input
                type="password"
                className="input-field"
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
            <div className="flex items-center justify-between pt-1">
              <button type="submit" disabled={submitting} className="btn-primary w-36">
                {submitting ? "Signing in..." : "Log in"}
              </button>
              <Link to="/forgot-password" className="text-sm font-medium text-steel hover:underline">
                Forgot password?
              </Link>
            </div>
          </form>

          <p className="mt-6 border-t border-line pt-4 text-xs text-muted">
            Accounts are created by a System Administrator (there is no self-registration). If you received a temporary
            password by email, sign in directly and optionally update it anytime on Profile &amp; Security.
          </p>
        </div>
      </div>
    </div>
  );
}

// =========================================================================
// SCREEN 2: Forgot Password / Reset
// =========================================================================
export function ForgotResetPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const initialToken = params.get("token") || "";

  const [step, setStep] = useState(initialToken ? 2 : 1);
  const [email, setEmail] = useState("");
  const [token, setToken] = useState(initialToken);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);

  const handleRequestLink = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    setBusy(true);
    try {
      const res = await apiRequest("/api/auth/forgot-password", {
        method: "POST",
        body: { email: email.trim() },
      });
      setInfo(res.message);
      if (res.dev_reset_token) {
        setToken(res.dev_reset_token);
        setStep(2);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    if (newPassword.length < 8) {
      setError("New password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New password and confirmation do not match.");
      return;
    }
    setBusy(true);
    try {
      const res = await apiRequest("/api/auth/reset-password", {
        method: "POST",
        body: { token: token.trim(), new_password: newPassword, confirm_password: confirmPassword },
      });
      setInfo(res.message);
      setTimeout(() => navigate("/login"), 1200);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas">
      <header className="bg-navy px-4 py-3 text-white shadow">
        <div className="mx-auto flex max-w-5xl items-center justify-between">
          <span className="text-lg font-bold">USI-BS — Forgot Password / Reset</span>
          <span className="text-xs text-blue-200">Screen 2</span>
        </div>
      </header>
      <div className="mx-auto max-w-2xl px-4 py-10">
        <div className="grid gap-6 md:grid-cols-2">
          <div className="card p-6">
            <h2 className="text-base font-bold text-navy">Step 1: Request reset link</h2>
            <p className="mt-1 text-xs text-muted">
              Enter your university email to receive a single-use expiring password reset link.
            </p>
            <form onSubmit={handleRequestLink} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-navy">University email</label>
                <input
                  type="email"
                  className="input-field"
                  placeholder="name@university.edu"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <button type="submit" disabled={busy} className="btn-primary">
                  Send reset link
                </button>
                <Link to="/login" className="btn-secondary">
                  Back to login
                </Link>
              </div>
            </form>
          </div>

          <div className="card p-6">
            <h2 className="text-base font-bold text-navy">Step 2: Save new password</h2>
            <p className="mt-1 text-xs text-muted">
              Enter the reset token from your email and choose a new password (min. 8 characters).
            </p>
            <form onSubmit={handleReset} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-navy">Reset token</label>
                <input
                  type="text"
                  className="input-field"
                  placeholder="Paste reset token"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-navy">New password</label>
                <input
                  type="password"
                  className="input-field"
                  placeholder="At least 8 characters"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-navy">Confirm new password</label>
                <input
                  type="password"
                  className="input-field"
                  placeholder="Re-enter new password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
              </div>
              <button type="submit" disabled={busy} className="btn-primary w-full">
                Save new password
              </button>
            </form>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-md border border-red-300 bg-red-50 px-4 py-2.5 text-sm text-red-800">{error}</div>
        )}
        {info && (
          <div className="mt-4 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
            {info}
          </div>
        )}
      </div>
    </div>
  );
}

// =========================================================================
// SCREEN 3: Profile and Security (All Roles)
// =========================================================================
export function ProfilePage() {
  const { user, refreshProfile } = useAuth();
  const [profile, setProfile] = useState(user);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [photoMsg, setPhotoMsg] = useState("");
  const [photoErr, setPhotoErr] = useState("");
  const [pwdMsg, setPwdMsg] = useState("");
  const [pwdErr, setPwdErr] = useState("");

  useEffect(() => {
    apiRequest("/api/profile").then(setProfile).catch(() => {});
  }, []);

  const handlePhotoUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setPhotoErr("");
    setPhotoMsg("");
    if (!["image/jpeg", "image/png"].includes(file.type)) {
      setPhotoErr("Please choose a JPG or PNG image file.");
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setPhotoErr("Image size must be 2 MB or less.");
      return;
    }
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await apiRequest("/api/profile/photo", { method: "POST", body: fd });
      setProfile((prev) => ({ ...prev, ...res.user }));
      await refreshProfile();
      setPhotoMsg("Profile photo updated.");
    } catch (err) {
      setPhotoErr(err.message);
    }
  };

  const handleRemovePhoto = async () => {
    setPhotoErr("");
    setPhotoMsg("");
    try {
      const res = await apiRequest("/api/profile/photo", { method: "DELETE" });
      setProfile((prev) => ({ ...prev, ...res.user }));
      await refreshProfile();
      setPhotoMsg("Profile photo removed.");
    } catch (err) {
      setPhotoErr(err.message);
    }
  };

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    setPwdErr("");
    setPwdMsg("");
    if (newPassword.length < 8) {
      setPwdErr("New password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwdErr("New password and confirmation do not match.");
      return;
    }
    try {
      const res = await apiRequest("/api/profile/password", {
        method: "PUT",
        body: { current_password: currentPassword, new_password: newPassword, confirm_password: confirmPassword },
      });
      setPwdMsg(res.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setPwdErr(err.message);
    }
  };

  const p = profile || user;
  if (!p) return null;

  return (
    <AppShell title="Profile and Security" screenNumber={3}>
      <div className="grid gap-6 md:grid-cols-3">
        {/* Left: Avatar & Read-only identity */}
        <div className="card p-6">
          <div className="flex flex-col items-center text-center">
            <div className="flex h-24 w-24 items-center justify-center overflow-hidden rounded-full border-4 border-gold bg-steel text-2xl font-bold text-white">
              {p.avatar_url ? (
                <img src={p.avatar_url} alt={p.full_name} className="h-full w-full object-cover" />
              ) : (
                p.initials
              )}
            </div>
            <h2 className="mt-3 text-lg font-bold text-navy">{p.full_name}</h2>
            <span className="text-xs font-semibold uppercase tracking-wide text-steel">{p.role}</span>

            <div className="mt-4 flex flex-wrap justify-center gap-2">
              <label
                className={`btn-primary cursor-pointer text-xs ${
                  p.allow_profile_photo_upload === false ? "pointer-events-none opacity-50" : ""
                }`}
              >
                Upload new photo
                <input
                  type="file"
                  accept=".jpg,.jpeg,.png"
                  className="hidden"
                  onChange={handlePhotoUpload}
                  disabled={p.allow_profile_photo_upload === false}
                />
              </label>
              <button type="button" onClick={handleRemovePhoto} className="btn-secondary text-xs">
                Remove photo
              </button>
            </div>
            <p className="mt-2 text-xs text-muted">
              {p.allow_profile_photo_upload === false
                ? "Profile photo uploads are disabled by the administrator."
                : "JPG or PNG, up to 2 MB."}
            </p>
            {photoErr && <p className="mt-2 text-xs font-medium text-red-700">{photoErr}</p>}
            {photoMsg && <p className="mt-2 text-xs font-medium text-emerald-700">{photoMsg}</p>}
          </div>

          <dl className="mt-6 space-y-2 border-t border-line pt-4 text-sm">
            <div className="flex justify-between gap-2">
              <dt className="font-semibold text-muted">University ID</dt>
              <dd className="font-medium text-ink">{p.university_id}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="font-semibold text-muted">Email</dt>
              <dd className="truncate font-medium text-ink">{p.email}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="font-semibold text-muted">Role</dt>
              <dd className="font-medium text-ink">{p.role}</dd>
            </div>
          </dl>
          <p className="mt-3 text-xs text-muted">
            Identity details are managed by a System Administrator. Email delivery is always active.
          </p>
        </div>

        {/* Right: Optional Password Change */}
        <div className="card p-6 md:col-span-2">
          <h2 className="text-lg font-bold text-navy">Change password (optional)</h2>
          <p className="mt-1 text-sm text-muted">
            You may update your temporary or current password here at any time (minimum 8 characters).
          </p>

          {pwdErr && <div className="mt-4 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">{pwdErr}</div>}
          {pwdMsg && <div className="mt-4 rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{pwdMsg}</div>}

          <form onSubmit={handlePasswordChange} className="mt-5 max-w-md space-y-4">
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Current password</label>
              <input
                type="password"
                className="input-field"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">New password</label>
              <input
                type="password"
                className="input-field"
                placeholder="At least 8 characters"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-navy">Confirm new password</label>
              <input
                type="password"
                className="input-field"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
            </div>
            <div className="flex gap-3 pt-1">
              <button type="submit" className="btn-primary">
                Update password
              </button>
              <button
                type="button"
                onClick={() => {
                  setCurrentPassword("");
                  setNewPassword("");
                  setConfirmPassword("");
                  setPwdErr("");
                  setPwdMsg("");
                }}
                className="btn-secondary"
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      </div>
    </AppShell>
  );
}
