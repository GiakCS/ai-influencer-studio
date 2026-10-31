import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import * as api from '../api';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [billing, setBilling] = useState(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const result = await api.me();
      setUser(result.user);
      setBilling(result.billing);
      return result;
    } catch {
      setUser(null);
      setBilling(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    api.setUnauthorizedHandler(() => { setUser(null); setBilling(null); });
    refresh();
  }, [refresh]);

  const login = async (email, password) => { await api.login(email, password); return refresh(); };
  const register = async (email, password, acceptTerms) => { await api.register(email, password, acceptTerms); return refresh(); };
  const logout = async () => {
    try { await api.logout(); } finally { setUser(null); setBilling(null); }
  };

  return (
    <AuthContext.Provider value={{ user, billing, loading, refresh, setBilling, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
