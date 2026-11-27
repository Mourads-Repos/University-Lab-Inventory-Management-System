import React, { createContext, useContext, useEffect, useState, useCallback, useRef } from "react";
import { apiRequest, getToken, setToken } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [badgeCount, setBadgeCount] = useState(0);
  const userRef = useRef(null);

  useEffect(() => {
    userRef.current = user;
  }, [user]);

  // Stable callback (empty deps) so pages depending on refreshBadges NEVER trigger re-fetch loops
  const refreshBadges = useCallback(async (u) => {
    const activeUser = u || userRef.current;
    if (!activeUser) return;
    try {
      if (activeUser.role === "Student" || activeUser.role === "Instructor") {
        const res = await apiRequest("/api/notifications?filter=unread");
        setBadgeCount(res.unread_count || 0);
      } else if (activeUser.role === "Technician") {
        const res = await apiRequest("/api/alerts/count");
        setBadgeCount(res.total_open_alerts || 0);
      } else {
        setBadgeCount(0);
      }
    } catch {
      // Never log out or disrupt UI on transient badge refresh errors
    }
  }, []);

  // Stable callback (empty deps) — only clears session on actual HTTP 401
  const refreshProfile = useCallback(async () => {
    const token = getToken();
    if (!token) {
      userRef.current = null;
      setUser(null);
      setLoading(false);
      return null;
    }
    try {
      const profile = await apiRequest("/api/profile");
      userRef.current = profile;
      setUser(profile);
      await refreshBadges(profile);
      return profile;
    } catch (err) {
      if (err?.status === 401) {
        setToken(null);
        userRef.current = null;
        setUser(null);
        setBadgeCount(0);
      }
      return null;
    } finally {
      setLoading(false);
    }
  }, [refreshBadges]);

  // Run strictly ONCE on initial app mount
  useEffect(() => {
    refreshProfile();
  }, [refreshProfile]);

  // React cleanly if any API call receives a genuine 401 (expired/revoked token)
  useEffect(() => {
    const onUnauthorized = () => {
      userRef.current = null;
      setUser(null);
      setBadgeCount(0);
    };
    window.addEventListener("usi_bs_unauthorized", onUnauthorized);
    return () => window.removeEventListener("usi_bs_unauthorized", onUnauthorized);
  }, []);

  const login = useCallback(async (email, password) => {
    const res = await apiRequest("/api/auth/login", {
      method: "POST",
      body: { email, password },
    });
    setToken(res.access_token);
    userRef.current = res.user;
    setUser(res.user);
    // Fetch badge count in background without blocking navigation
    refreshBadges(res.user);
    return res;
  }, [refreshBadges]);

  const logout = useCallback(() => {
    setToken(null);
    userRef.current = null;
    setUser(null);
    setBadgeCount(0);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        setUser,
        loading,
        badgeCount,
        setBadgeCount,
        refreshBadges,
        refreshProfile,
        login,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}

export function landingRouteForRole(role) {
  const map = {
    Student: "/student/catalog",
    Technician: "/tech/dashboard",
    Instructor: "/instructor/catalog",
    Administrator: "/admin/users",
  };
  return map[role] || "/login";
}
