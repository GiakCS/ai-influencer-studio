import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import AuthCard from '../components/AuthCard';
import { useAuth } from '../context/AuthContext';
import { errorMessage } from '../api';

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [accept, setAccept] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    if (password.length < 8) { toast.error('La password deve avere almeno 8 caratteri'); return; }
    if (password !== confirm) { toast.error('Le due password non coincidono'); return; }
    if (!accept) { toast.error('Conferma di essere maggiorenne e di accettare le condizioni'); return; }
    setBusy(true);
    try {
      const result = await register(email.trim(), password, accept);
      navigate(result?.billing?.active ? '/studio' : '/abbonamento', { replace: true });
    } catch (error) {
      toast.error(errorMessage(error, 'Registrazione non riuscita'));
      setBusy(false);
    }
  };

  return (
    <AuthCard
      title="Crea il tuo studio"
      subtitle="Bastano email e password."
      footer={<>Hai già un account? <Link to="/accedi" className="gradient-text font-semibold">Accedi</Link></>}
    >
      <form onSubmit={submit} className="flex flex-col gap-4" data-testid="register-form">
        <label className="block">
          <span className="block text-[13px] font-semibold text-[var(--muted)] mb-1.5">Email</span>
          <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="field" data-testid="register-email-input" />
        </label>
        <label className="block">
          <span className="block text-[13px] font-semibold text-[var(--muted)] mb-1.5">Password (almeno 8 caratteri)</span>
          <input type="password" autoComplete="new-password" required minLength={8} maxLength={72} value={password} onChange={(e) => setPassword(e.target.value)} className="field" data-testid="register-password-input" />
        </label>
        <label className="block">
          <span className="block text-[13px] font-semibold text-[var(--muted)] mb-1.5">Ripeti la password</span>
          <input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} className="field" data-testid="register-confirm-input" />
        </label>
        <label className="flex items-start gap-3 text-sm text-[var(--muted)] cursor-pointer">
          <input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} className="mt-1 accent-[#ff2fb0]" data-testid="register-terms-checkbox" />
          <span>Confermo di avere almeno 18 anni. Userò lo studio solo per contenuti SFW e non creerò immagini di persone reali.</span>
        </label>
        <button type="submit" disabled={busy} className="btn-primary w-full mt-1" data-testid="register-submit-button">
          {busy && <Loader2 className="spin" size={18} aria-hidden="true" />} Crea account
        </button>
      </form>
    </AuthCard>
  );
}
