import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { api, setAccessToken } from '@/services/api';
import type {
  Business,
  BusinessSwitchResponse,
  MembershipSummary,
  TokenResponse,
  User,
} from '@/types';

interface AuthState {
  user: User | null;
  businesses: Business[];
  activeBusiness: Business | null;
  membership: MembershipSummary | null;
  isAuthenticated: boolean;
  isLoading: boolean;
}

interface AuthContextType extends AuthState {
  login: (email: string, password: string) => Promise<void>;
  loginWithGoogle: (code: string, state: string) => Promise<void>;
  register: (email: string, password: string, full_name: string) => Promise<void>;
  logout: () => Promise<void>;
  switchBusiness: (businessId: string) => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<AuthState>({
    user: null,
    businesses: [],
    activeBusiness: null,
    membership: null,
    isAuthenticated: false,
    isLoading: true,
  });

  const loadWorkspaceContext = useCallback(async (preferredBusinessId?: string | null) => {
    const user = await api.get<User>('/auth/me');
    const { items: businesses } = await api.get<{ items: Business[]; total: number }>('/businesses');

    let activeBusiness: Business | null = null;
    let membership: MembershipSummary | null = null;

    const target =
      (preferredBusinessId && businesses.find((b) => b.id === preferredBusinessId)) ||
      businesses[0] ||
      null;

    if (target) {
      api.setBusinessId(target.id);
      const switched = await api.post<BusinessSwitchResponse>(`/businesses/${target.id}/switch`);
      activeBusiness = switched.business;
      membership = switched.membership;
    } else {
      api.setBusinessId(null);
    }

    setState({
      user,
      businesses,
      activeBusiness,
      membership,
      isAuthenticated: true,
      isLoading: false,
    });
  }, []);

  useEffect(() => {
    (async () => {
      const token = await api.refresh();
      if (token) {
        try {
          await loadWorkspaceContext();
          return;
        } catch {
          setAccessToken(null);
        }
      }
      setState((s) => ({ ...s, isLoading: false }));
    })();
  }, [loadWorkspaceContext]);

  const login = async (email: string, password: string) => {
    const data = await api.post<TokenResponse>('/auth/login', { email, password });
    setAccessToken(data.access_token);
    await loadWorkspaceContext();
  };

  const loginWithGoogle = useCallback(
    async (code: string, state: string) => {
      const data = await api.post<TokenResponse>('/auth/google/callback', { code, state });
      setAccessToken(data.access_token);
      await loadWorkspaceContext();
    },
    [loadWorkspaceContext]
  );

  const register = async (email: string, password: string, full_name: string) => {
    await api.post('/auth/register', { email, password, full_name });
  };

  const logout = async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      // Ignore logout network failures on client cleanup
    }
    setAccessToken(null);
    api.setBusinessId(null);
    setState({
      user: null,
      businesses: [],
      activeBusiness: null,
      membership: null,
      isAuthenticated: false,
      isLoading: false,
    });
  };

  const switchBusiness = async (businessId: string) => {
    api.setBusinessId(businessId);
    const switched = await api.post<BusinessSwitchResponse>(`/businesses/${businessId}/switch`);
    setState((s) => ({
      ...s,
      activeBusiness: switched.business,
      membership: switched.membership,
    }));
  };

  const refreshUser = async () => {
    await loadWorkspaceContext(state.activeBusiness?.id);
  };

  return (
    <AuthContext.Provider
      value={{
        ...state,
        login,
        loginWithGoogle,
        register,
        logout,
        switchBusiness,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
