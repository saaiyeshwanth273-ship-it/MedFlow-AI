import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, registerUnauthorizedHandler } from "../api/client";
import type { UserProfile } from "../api/types";

interface AuthState {
  user: UserProfile | null;
  asOfDate: string | null;
  loading: boolean;
  sessionMessage: string | null;
  clearSessionMessage: () => void;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [asOfDate, setAsOfDate] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionMessage, setSessionMessage] = useState<string | null>(null);

  const clearSessionMessage = useCallback(() => setSessionMessage(null), []);

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      setUser(null);
      setAsOfDate(null);
      setSessionMessage("Your session has expired. Please sign in again.");
    });
    return () => registerUnauthorizedHandler(null);
  }, []);

  const refreshSession = useCallback(async () => {
    try {
      const me = await api.me();
      setUser(me.user);
      setAsOfDate(me.as_of_date);
    } catch {
      setUser(null);
      setAsOfDate(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .me()
      .then((me) => {
        if (!active) return;
        setUser(me.user);
        setAsOfDate(me.as_of_date);
      })
      .catch(() => {
        if (!active) return;
        setUser(null);
        setAsOfDate(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(
    async (username: string, password: string) => {
      const profile = await api.login(username, password);
      setSessionMessage(null);
      setUser(profile);
      await refreshSession();
    },
    [refreshSession],
  );

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setSessionMessage(null);
      setUser(null);
      setAsOfDate(null);
    }
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      user,
      asOfDate,
      loading,
      sessionMessage,
      clearSessionMessage,
      login,
      logout,
      refreshSession,
    }),
    [user, asOfDate, loading, sessionMessage, clearSessionMessage, login, logout, refreshSession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return ctx;
}
