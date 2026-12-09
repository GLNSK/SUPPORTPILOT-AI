import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, getAccessToken, setAccessToken } from './api';
import type { AuthSession, OrganizationSummary, RoleName, UserSummary } from '../types';

interface AuthContextValue {
  user: UserSummary | null;
  organization: OrganizationSummary | null;
  role: RoleName | null;
  permissions: string[];
  loading: boolean;
  setSession: (session: AuthSession) => void;
  refreshMe: () => Promise<void>;
  logout: () => Promise<void>;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [organization, setOrganization] = useState<OrganizationSummary | null>(null);
  const [role, setRole] = useState<RoleName | null>(null);
  const [permissions, setPermissions] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  const applySession = useCallback((session: AuthSession) => {
    if (session.access_token) {
      setAccessToken(session.access_token);
    }
    setUser(session.user);
    setOrganization(session.organization);
    setRole(session.role);
    setPermissions(session.permissions || []);
  }, []);

  const refreshMe = useCallback(async () => {
    const token = getAccessToken();
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const me = await api.get<AuthSession>('/auth/me');
      setUser(me.user);
      setOrganization(me.organization);
      setRole(me.role);
      setPermissions(me.permissions || []);
    } catch {
      setAccessToken(null);
      setUser(null);
      setOrganization(null);
      setRole(null);
      setPermissions([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      // ignore network error on logout
    }
    setAccessToken(null);
    setUser(null);
    setOrganization(null);
    setRole(null);
    setPermissions([]);
  }, []);

  const hasPermission = useCallback(
    (perm: string) => permissions.includes(perm),
    [permissions]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        organization,
        role,
        permissions,
        loading,
        setSession: applySession,
        refreshMe,
        logout,
        hasPermission,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
