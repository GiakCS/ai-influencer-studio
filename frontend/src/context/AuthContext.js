import React, { createContext, useContext, useState, useCallback } from 'react';

const STUDIO_PIN = '6824';
const KEY = 'studio_unlocked';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [unlocked, setUnlocked] = useState(() => localStorage.getItem(KEY) === '1');

  const tryUnlock = useCallback((code) => {
    if (code === STUDIO_PIN) {
      localStorage.setItem(KEY, '1');
      setUnlocked(true);
      return true;
    }
    return false;
  }, []);

  const lock = useCallback(() => {
    localStorage.removeItem(KEY);
    setUnlocked(false);
  }, []);

  return (
    <AuthContext.Provider value={{ unlocked, tryUnlock, lock }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
