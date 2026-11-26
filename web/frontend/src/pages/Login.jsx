import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import AuthCard from '../components/AuthCard';
import { useAuth } from '../context/AuthContext';
import { errorMessage } from '../api';

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await login(email.trim(), password);
      const from = location.state?.from;
      // Il pannello del blog non richiede l'abbonamento allo Studio
      const target = from?.startsWith('/admin') ? from : (result?.billing?.active ? (from || '/studio') : '/abbonamento');
      navigate(target, { replace: true });
    } catch (error) {
      toast.error(errorMessage(error, 'Accesso non riuscito'));
      setBusy(false);
    }
  };

  return (
    <AuthCard
      title="Bentornata nel tuo studio"
      subtitle="Accedi con email e password."
      footer={<>Non hai un account? <Link to="/registrati" className="gradient-text font-semibold">Registrati</Link></>}
    >
      <form onSubmit={submit} className="flex flex-col gap-4" data-testid="login-form">
        <label className="block">
          <span className="block text-[13px] font-semibold text-[var(--muted)] mb-1.5">Email</span>
          <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="field" data-testid="login-email-input" />
        </label>
        <label className="block">
          <span className="block text-[13px] font-semibold text-[var(--muted)] mb-1.5">Password</span>
          <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className="field" data-testid="login-password-input" />
        </label>
        <button type="submit" disabled={busy} className="btn-primary w-full mt-1" data-testid="login-submit-button">
          {busy && <Loader2 className="spin" size={18} aria-hidden="true" />} Accedi
        </button>
      </form>
    </AuthCard>
  );
}
