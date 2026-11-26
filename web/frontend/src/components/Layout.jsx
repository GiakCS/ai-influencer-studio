import React from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { LogOut, Sparkles, User } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const UsagePill = ({ usage }) => {
  if (!usage) return null;
  return (
    <span className="hidden sm:inline text-xs text-[var(--muted)] card-surface rounded-full px-3 py-1.5" data-testid="usage-pill">
      {usage.photo_limit - usage.photos} foto · {usage.video_limit - usage.videos} video rimasti
    </span>
  );
};

export default function Layout() {
  const { user, billing, logout } = useAuth();
  const navigate = useNavigate();
  const linkClass = ({ isActive }) => `text-sm font-semibold ${isActive ? 'text-white' : 'text-[var(--muted)] hover:text-white'}`;

  const signOut = async () => {
    await logout();
    navigate('/accedi');
  };

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-[var(--border)] bg-[var(--bg-2)]/80 backdrop-blur sticky top-0 z-30">
        <div className="app-shell h-16 flex items-center gap-6">
          <Link to="/studio" className="flex items-center gap-2 font-extrabold" style={{ fontFamily: 'Outfit, sans-serif' }}>
            <span className="gradient-brand w-8 h-8 rounded-xl flex items-center justify-center"><Sparkles size={16} className="text-white" aria-hidden="true" /></span>
            <span className="hidden sm:inline">AI Influencer <span className="gradient-text">Studio</span></span>
          </Link>
          <nav className="flex items-center gap-5">
            {billing?.active && <NavLink to="/studio" end className={linkClass}>Studio</NavLink>}
            <NavLink to="/account" className={linkClass}>Account</NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-3">
            {billing?.active && <UsagePill usage={billing.usage} />}
            <span className="hidden md:flex items-center gap-1.5 text-sm text-[var(--muted)]"><User size={15} aria-hidden="true" />{user?.email}</span>
            <button onClick={signOut} className="btn-ghost !px-3 !py-2" aria-label="Esci" data-testid="logout-button"><LogOut size={16} aria-hidden="true" /></button>
          </div>
        </div>
      </header>
      <main className="flex-1 py-8"><Outlet /></main>
      <footer className="border-t border-[var(--border)] py-5 text-center text-xs text-[var(--muted)]">
        Solo contenuti SFW · I contenuti sono generati con l'AI: segnalalo quando li pubblichi.
      </footer>
    </div>
  );
}
