import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Loader2, LogOut, Settings } from 'lucide-react';
import { toast } from 'sonner';
import { useAuth } from '../context/AuthContext';
import { billingStatus, errorMessage, logoutAll, openPortal } from '../api';

const STATUS_LABELS = {
  active: 'Attivo', trialing: 'In prova', past_due: 'Pagamento in ritardo', unpaid: 'Non pagato',
  canceled: 'Disdetto', incomplete: 'In attesa di pagamento', incomplete_expired: 'Scaduto',
};

const Meter = ({ label, used, limit }) => (
  <div>
    <div className="flex justify-between text-sm mb-1.5"><span>{label}</span><span className="text-[var(--muted)]">{used} / {limit}</span></div>
    <div className="h-2 rounded-full bg-[var(--bg)] overflow-hidden"><div className="h-full gradient-brand" style={{ width: `${Math.min(100, Math.round((used / Math.max(limit, 1)) * 100))}%` }} /></div>
  </div>
);

export default function Account() {
  const { user, billing, setBilling, logout } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);

  useEffect(() => { billingStatus().then(setBilling).catch(() => {}); }, [setBilling]);

  const portal = async () => {
    setBusy(true);
    try {
      window.location.assign((await openPortal()).url);
    } catch (error) {
      toast.error(errorMessage(error, 'Portale non disponibile'));
      setBusy(false);
    }
  };

  const signOutEverywhere = async () => {
    await logoutAll();
    await logout();
    navigate('/accedi');
  };

  const renewal = billing?.current_period_end ? new Date(billing.current_period_end).toLocaleDateString('it-IT') : null;
  return (
    <div className="app-shell max-w-[720px] fade-in">
      <h1 className="text-3xl font-extrabold mb-6">Account</h1>
      <section className="card-surface rounded-2xl p-6 mb-5">
        <p className="text-sm text-[var(--muted)]">Email</p>
        <p className="font-semibold mb-4" data-testid="account-email">{user?.email}</p>
        <p className="text-sm text-[var(--muted)]">Abbonamento</p>
        {billing?.billing_disabled ? (
          <p className="font-semibold">Modalità demo: pagamenti disattivati</p>
        ) : (
          <>
            <p className="font-semibold" data-testid="subscription-status">
              {STATUS_LABELS[billing?.status] || 'Nessun abbonamento'}
              {renewal && billing?.active && (billing.cancel_at_period_end ? ` · termina il ${renewal}` : ` · si rinnova il ${renewal}`)}
            </p>
            <div className="flex flex-wrap gap-3 mt-4">
              {billing?.status ? (
                <button onClick={portal} disabled={busy} className="btn-ghost" data-testid="manage-subscription-button">
                  {busy ? <Loader2 className="spin" size={16} aria-hidden="true" /> : <Settings size={16} aria-hidden="true" />} Gestisci o disdici
                </button>
              ) : null}
              {!billing?.active && <Link to="/abbonamento" className="btn-primary">Abbonati</Link>}
            </div>
          </>
        )}
      </section>
      {billing?.usage && (
        <section className="card-surface rounded-2xl p-6 mb-5 flex flex-col gap-4" data-testid="usage-section">
          <h2 className="font-bold">Utilizzo di questo mese</h2>
          <Meter label="Foto" used={billing.usage.photos} limit={billing.usage.photo_limit} />
          <Meter label="Video" used={billing.usage.videos} limit={billing.usage.video_limit} />
          <p className="text-xs text-[var(--muted)]">I contatori ripartono il primo giorno di ogni mese. Le generazioni non riuscite non vengono conteggiate.</p>
        </section>
      )}
      <button onClick={signOutEverywhere} className="btn-ghost" data-testid="logout-all-button"><LogOut size={16} aria-hidden="true" /> Esci da tutti i dispositivi</button>
    </div>
  );
}
