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
import BlogHome from './pages/blog/BlogHome';
import BlogPost from './pages/blog/BlogPost';
import BlogAbout from './pages/blog/BlogAbout';
import AdminDashboard from './pages/blog/AdminDashboard';
import AdminSettings from './pages/blog/AdminSettings';
import AdminConnections from './pages/blog/AdminConnections';
import BlogNotFound from './pages/blog/BlogNotFound';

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
  const location = useLocation();
  if (loading) return <FullPageSpinner />;
  if (user) return <Navigate to={location.state?.from || '/studio'} replace />;
  return <Outlet />;
};

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* Blog pubblico */}
          <Route path="/" element={<BlogHome />} />
          <Route path="/post/:id" element={<BlogPost />} />
          <Route path="/about" element={<BlogAbout />} />
          <Route element={<GuestOnly />}>
            <Route path="/accedi" element={<Login />} />
            <Route path="/registrati" element={<Register />} />
          </Route>
          <Route element={<RequireUser />}>
            {/* Pannello admin del blog: il backend verifica BLOG_ADMIN_EMAILS */}
            <Route path="/admin" element={<AdminDashboard />} />
            <Route path="/admin/impostazioni" element={<AdminSettings />} />
            <Route path="/admin/collegamenti" element={<AdminConnections />} />
            <Route element={<Layout />}>
              <Route path="/abbonamento" element={<Subscribe />} />
              <Route path="/abbonamento/ok" element={<SubscribeSuccess />} />
              <Route path="/account" element={<Account />} />
              <Route element={<RequireSubscription />}>
                <Route path="/studio" element={<Roster />} />
                <Route path="/studio/crea" element={<CreateCharacter />} />
                <Route path="/studio/modella/:id" element={<CharacterDetail />} />
              </Route>
            </Route>
          </Route>
          <Route path="*" element={<BlogNotFound />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="top-center" theme="dark" richColors />
    </AuthProvider>
  );
}
