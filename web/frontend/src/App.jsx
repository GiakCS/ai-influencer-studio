import React from 'react';
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { Toaster } from 'sonner';
import { AuthProvider, useAuth } from './context/AuthContext';
import Layout from './components/Layout';
import Login from './pages/Login';
import Register from './pages/Register';
import Subscribe from './pages/Subscribe';
import SubscribeSuccess from './pages/SubscribeSuccess';
import Account from './pages/Account';
import Roster from './pages/Roster';
import CreateCharacter from './pages/CreateCharacter';
import CharacterDetail from './pages/CharacterDetail';

const FullPageSpinner = () => (
  <div className="min-h-screen flex items-center justify-center"><Loader2 className="spin text-[var(--pink)]" size={32} /></div>
);

// Signed-in users only
const RequireUser = () => {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <FullPageSpinner />;
  if (!user) return <Navigate to="/accedi" replace state={{ from: location.pathname }} />;
  return <Outlet />;
};

// Signed-in users with an active subscription
const RequireSubscription = () => {
  const { billing } = useAuth();
  if (!billing?.active) return <Navigate to="/abbonamento" replace />;
  return <Outlet />;
};

const GuestOnly = () => {
  const { user, loading } = useAuth();
  if (loading) return <FullPageSpinner />;
  if (user) return <Navigate to="/" replace />;
  return <Outlet />;
};

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<GuestOnly />}>
            <Route path="/accedi" element={<Login />} />
            <Route path="/registrati" element={<Register />} />
          </Route>
          <Route element={<RequireUser />}>
            <Route element={<Layout />}>
              <Route path="/abbonamento" element={<Subscribe />} />
              <Route path="/abbonamento/ok" element={<SubscribeSuccess />} />
              <Route path="/account" element={<Account />} />
              <Route element={<RequireSubscription />}>
                <Route path="/" element={<Roster />} />
                <Route path="/crea" element={<CreateCharacter />} />
                <Route path="/modella/:id" element={<CharacterDetail />} />
              </Route>
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="top-center" theme="dark" richColors />
    </AuthProvider>
  );
}
