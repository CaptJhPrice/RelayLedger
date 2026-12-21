import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { api, ApiError, unwrap, type Models } from "../api/client";

type AuthState = {
  user: Models["Me"] | null;
  loading: boolean;
  unavailable: boolean;
  refresh: () => Promise<void>;
  signIn: (login: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
};
const AuthContext = createContext<AuthState | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Models["Me"] | null>(null);
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);

  async function refresh() {
    setLoading(true);
    setUnavailable(false);
    try {
      setUser(unwrap(await api.GET("/api/v1/me")));
    } catch (error) {
      setUser(null);
      if (!(error instanceof ApiError && error.status === 401))
        setUnavailable(true);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    const expired = () => {
      setUser(null);
      setLoading(false);
    };
    window.addEventListener("relayledger:expired", expired);
    void refresh();
    return () => window.removeEventListener("relayledger:expired", expired);
  }, []);
  async function signIn(login: string, password: string) {
    const next = unwrap(
      await api.POST("/api/v1/auth/login", { body: { login, password } }),
    );
    setUnavailable(false);
    setUser(next);
  }
  async function signOut() {
    const result = await api.POST("/api/v1/auth/logout");
    if (!result.response.ok)
      throw new ApiError(
        result.response.status,
        "logout_failed",
        "Sign out failed. Try again.",
      );
    setUser(null);
  }
  return (
    <AuthContext.Provider
      value={{ user, loading, unavailable, refresh, signIn, signOut }}
    >
      {children}
    </AuthContext.Provider>
  );
}
export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("Auth provider missing");
  return auth;
}
type TenantContextValue = {
  tenant: Models["Membership"] | null;
  selectTenant: (id: string) => void;
};
const TenantContext = createContext<TenantContextValue | undefined>(undefined);

export function TenantProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [selected, setSelected] = useState(
    () => localStorage.getItem("rl-tenant") ?? "",
  );
  const memberships = user?.memberships ?? [];
  const tenant =
    memberships.find((item) => item.tenant_id === selected) ??
    memberships[0] ??
    null;
  function selectTenant(id: string) {
    setSelected(id);
    localStorage.setItem("rl-tenant", id);
  }
  return (
    <TenantContext.Provider value={{ tenant, selectTenant }}>
      {children}
    </TenantContext.Provider>
  );
}
export function useTenant() {
  const value = useContext(TenantContext);
  if (!value) throw new Error("Tenant provider missing");
  return value;
}
