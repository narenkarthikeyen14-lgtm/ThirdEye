import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { setOnAuthFailure } from "../services/apiClient";
import {
  login as loginRequest,
  logout as logoutRequest,
  restoreSession,
} from "../services/authService";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [isInitializing, setIsInitializing] = useState(true);

  useEffect(() => {
    setOnAuthFailure(() => {
      setUser(null);
    });
    return () => setOnAuthFailure(null);
  }, []);

  useEffect(() => {
    let active = true;

    async function initAuth() {
      try {
        const profile = await restoreSession();
        if (active) {
          setUser(profile);
        }
      } finally {
        if (active) {
          setIsInitializing(false);
        }
      }
    }

    initAuth();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async ({ email, password, rememberMe = false }) => {
    const result = await loginRequest({ email, password, rememberMe });
    if (result.ok && result.user) {
      setUser(result.user);
    }
    return result;
  }, []);

  const logout = useCallback(async (allSessions = false) => {
    await logoutRequest(allSessions);
    setUser(null);
  }, []);

  const roles = useMemo(() => user?.roles ?? [], [user]);
  const permissions = useMemo(() => user?.permissions ?? [], [user]);

  const hasPermission = useCallback(
    (permission) => {
      if (!permission) return false;
      return permissions.includes(permission);
    },
    [permissions]
  );

  const value = useMemo(
    () => ({
      user,
      roles,
      permissions,
      isAuthenticated: Boolean(user),
      isInitializing,
      login,
      logout,
      hasPermission,
    }),
    [user, roles, permissions, isInitializing, login, logout, hasPermission]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
