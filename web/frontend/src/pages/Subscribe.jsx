import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Check, CreditCard, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { useAuth } from '../context/AuthContext';
import { errorMessage, startCheckout } from '../api';

const euro = (cents) => (cents / 100).toLocaleString('it-IT', { style: 'currency', currency: 'EUR' });

export default function Subscribe() {
  const { billing } = useAuth();
  const [busy, setBusy] = useState(false);

  if (billing?.active) {
    return (
      <div className="app-shell max-w-[560px] text-center fade-in">
        <h1 className="text-3xl font-extrabold mb-3">Il tuo abbonamento è attivo</h1>
        <p className="text-[var(--muted)] mb-6">Puoi usare tutte le funzioni dello studio.</p>
        <Link to="/studio" className="btn-primary">Vai allo studio</Link>
      </div>
    );
  }

  const pay = async () => {
    setBusy(true);
    try {
      const { url } = await startCheckout();
      window.location.assign(url);
    } catch (error) {
      toast.error(errorMessage(error, 'Impossibile aprire il pagamento'));
      setBusy(false);
    }
  };

  const usage = billing?.usage;
  const perks = [
    'Fino a 10 modelle AI con identità coerente',
    `${usage?.photo_limit ?? 40} foto al mese in stile smartphone`,
    `${usage?.video_limit ?? 4} short video al mese da 3 o 5 secondi`,
    'Galleria con salvataggio sul tuo computer',
    'Disdici quando vuoi',
  ];

  return (
    <div className="app-shell max-w-[560px] fade-in">
      <div className="text-center mb-7">
        <p className="text-[12px] font-bold tracking-[0.25em] gradient-text mb-2">ABBONAMENTO</p>
        <h1 className="text-3xl font-extrabold mb-2">Attiva il tuo studio</h1>
        <p className="text-[var(--muted)]">Un solo piano, tutto incluso.</p>
      </div>
      <div className="card-surface rounded-3xl p-7" data-testid="plan-card">
        <div className="flex items-baseline gap-2 mb-5">
          <span className="text-5xl font-extrabold" style={{ fontFamily: 'Outfit, sans-serif' }}>{euro(billing?.price_cents ?? 500)}</span>
          <span className="text-[var(--muted)]">/ mese</span>
        </div>
        <ul className="flex flex-col gap-3 mb-7">
          {perks.map((perk) => (
            <li key={perk} className="flex gap-3 text-sm"><Check size={18} className="text-[var(--pink)] flex-shrink-0" aria-hidden="true" />{perk}</li>
          ))}
        </ul>
        <button onClick={pay} disabled={busy} className="btn-primary w-full !py-4" data-testid="checkout-button">
          {busy ? <Loader2 className="spin" size={18} aria-hidden="true" /> : <CreditCard size={18} aria-hidden="true" />}
          Abbonati con Stripe
        </button>
        <p className="text-xs text-[var(--muted)] mt-3 text-center">Pagamento sicuro su Stripe. Il rinnovo è mensile e puoi disdire dalla pagina Account.</p>
      </div>
    </div>
  );
}
