import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, landingRouteForRole, useAuth } from "./context/AuthContext";
import { ForgotResetPage, LoginPage, ProfilePage } from "./pages/GeneralPages";
import {
  LoanDetailsView,
  NotificationsView,
  StudentCatalogPage,
  StudentItemRequestPage,
  StudentLoansPage,
  StudentRequestsPage,
} from "./pages/StudentPages";
import {
  InstructorCatalogPage,
  InstructorItemDetailsPage,
  InstructorQuotaRequestPage,
  InstructorQuotasPage,
} from "./pages/InstructorPages";
import {
  TechAlertsPage,
  TechBorrowLogPage,
  TechCheckoutPage,
  TechDashboardPage,
  TechRequestsQueuePage,
  TechReturnPage,
} from "./pages/TechnicianPages";
import { AddEditItemPage, InventoryManagementPage, ReportsPage } from "./pages/SharedStaffPages";
import {
  AdminAuditLogPage,
  AdminCategoriesPage,
  AdminCreateEditUserPage,
  AdminSettingsPage,
  AdminUsersPage,
} from "./pages/AdminPages";

function Protected({ roles, children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="flex min-h-screen items-center justify-center text-sm text-muted">Loading USI-BS...</div>;
  }
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) {
    return <Navigate to={landingRouteForRole(user.role)} replace />;
  }
  return children;
}

function HomeRedirect() {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={landingRouteForRole(user.role)} replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<HomeRedirect />} />

          {/* General Screens (1–3) */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/forgot-password" element={<ForgotResetPage />} />
          <Route path="/reset-password" element={<ForgotResetPage />} />
          <Route path="/profile" element={<Protected><ProfilePage /></Protected>} />

          {/* Student Screens (4–10) */}
          <Route path="/student/catalog" element={<Protected roles={["Student"]}><StudentCatalogPage /></Protected>} />
          <Route path="/student/items/:id/borrow" element={<Protected roles={["Student"]}><StudentItemRequestPage mode="borrow" /></Protected>} />
          <Route path="/student/items/:id/issue" element={<Protected roles={["Student"]}><StudentItemRequestPage mode="issue" /></Protected>} />
          <Route path="/student/loans" element={<Protected roles={["Student"]}><StudentLoansPage /></Protected>} />
          <Route path="/student/loans/:id" element={<Protected roles={["Student"]}><LoanDetailsView isTechnician={false} /></Protected>} />
          <Route path="/student/requests" element={<Protected roles={["Student"]}><StudentRequestsPage /></Protected>} />
          <Route path="/student/notifications" element={<Protected roles={["Student"]}><NotificationsView isInstructor={false} /></Protected>} />

          {/* Technician Screens (11–20) */}
          <Route path="/tech/dashboard" element={<Protected roles={["Technician"]}><TechDashboardPage /></Protected>} />
          <Route path="/tech/requests" element={<Protected roles={["Technician"]}><TechRequestsQueuePage /></Protected>} />
          <Route path="/tech/checkout" element={<Protected roles={["Technician"]}><TechCheckoutPage /></Protected>} />
          <Route path="/tech/returns" element={<Protected roles={["Technician"]}><TechReturnPage /></Protected>} />
          <Route path="/tech/borrow-log" element={<Protected roles={["Technician"]}><TechBorrowLogPage /></Protected>} />
          <Route path="/tech/loans/:id" element={<Protected roles={["Technician"]}><LoanDetailsView isTechnician={true} /></Protected>} />
          <Route path="/tech/inventory" element={<Protected roles={["Technician"]}><InventoryManagementPage isAdmin={false} /></Protected>} />
          <Route path="/tech/inventory/new" element={<Protected roles={["Technician"]}><AddEditItemPage isAdmin={false} /></Protected>} />
          <Route path="/tech/inventory/:id/edit" element={<Protected roles={["Technician"]}><AddEditItemPage isAdmin={false} /></Protected>} />
          <Route path="/tech/alerts" element={<Protected roles={["Technician"]}><TechAlertsPage /></Protected>} />
          <Route path="/tech/reports" element={<Protected roles={["Technician"]}><ReportsPage isAdmin={false} /></Protected>} />

          {/* Instructor Screens (21–25) */}
          <Route path="/instructor/catalog" element={<Protected roles={["Instructor"]}><InstructorCatalogPage /></Protected>} />
          <Route path="/instructor/items/:id" element={<Protected roles={["Instructor"]}><InstructorItemDetailsPage /></Protected>} />
          <Route path="/instructor/quotas/new" element={<Protected roles={["Instructor"]}><InstructorQuotaRequestPage /></Protected>} />
          <Route path="/instructor/quotas" element={<Protected roles={["Instructor"]}><InstructorQuotasPage /></Protected>} />
          <Route path="/instructor/notifications" element={<Protected roles={["Instructor"]}><NotificationsView isInstructor={true} /></Protected>} />

          {/* Administrator Screens (26–33) */}
          <Route path="/admin/users" element={<Protected roles={["Administrator"]}><AdminUsersPage /></Protected>} />
          <Route path="/admin/users/new" element={<Protected roles={["Administrator"]}><AdminCreateEditUserPage /></Protected>} />
          <Route path="/admin/users/:id/edit" element={<Protected roles={["Administrator"]}><AdminCreateEditUserPage /></Protected>} />
          <Route path="/admin/categories" element={<Protected roles={["Administrator"]}><AdminCategoriesPage /></Protected>} />
          <Route path="/admin/inventory" element={<Protected roles={["Administrator"]}><InventoryManagementPage isAdmin={true} /></Protected>} />
          <Route path="/admin/inventory/new" element={<Protected roles={["Administrator"]}><AddEditItemPage isAdmin={true} /></Protected>} />
          <Route path="/admin/inventory/:id/edit" element={<Protected roles={["Administrator"]}><AddEditItemPage isAdmin={true} /></Protected>} />
          <Route path="/admin/settings" element={<Protected roles={["Administrator"]}><AdminSettingsPage /></Protected>} />
          <Route path="/admin/audit-log" element={<Protected roles={["Administrator"]}><AdminAuditLogPage /></Protected>} />
          <Route path="/admin/reports" element={<Protected roles={["Administrator"]}><ReportsPage isAdmin={true} /></Protected>} />

          <Route path="*" element={<HomeRedirect />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
