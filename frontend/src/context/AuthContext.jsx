import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import { apiRequest, getToken, setToken } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [badgeCount, setBadgeCount] = useState(0);

  const refreshBadges = useCallback(async (u) => {
    const activeUser = u || user;
    if (!activeUser) return;
    try {
      if (activeUser.role === "Student" || activeUser.role === "Instructor") {
        const res = await apiRequest("/api/notifications?filter=unread");
        setBadgeCount(res.unread_count || 0);
      } else if (activeUser.role === "Technician") {
        const res = await apiRequest("/api/alerts");
        setBadgeCount(res.total_open_alerts || 0);
      } else {
        setBadgeCount(0);
      }
    } catch {
      // Ignore badge refresh errors
    }
  }, [user]);

  const refreshProfile = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return null;
    }
    try {
      const profile = await apiRequest("/api/profile");
      setUser(profile);
      await refreshBadges(profile);
      return profile;
    } catch {
      setToken(null);
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, [refreshBadges]);

  useEffect(() => {
    refreshProfile();
  }, [refreshProfile]);

  const login = async (email, password) => {
    const res = await apiRequest("/api/auth/login", {
      method: "POST",
      body: { email, password },
    });
    setToken(res.access_token);
    setUser(res.user);
    await refreshBadges(res.user);
    return res;
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    setBadgeCount(0);
  };

  return (
    <AuthContext.Provider value={{ user, setUser, loading, badgeCount, refreshBadges, refreshProfile, login, logout }}>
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
