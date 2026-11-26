import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Loader2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { errorMessage, syncCheckout } from '../api';

export default function SubscribeSuccess() {
  const [params] = useSearchParams();
  const { setBilling } = useAuth();
  const navigate = useNavigate();
  const [state, setState] = useState({ phase: 'checking', message: '' });

  useEffect(() => {
    const sessionId = params.get('session_id');
    if (!sessionId) { setState({ phase: 'error', message: 'Pagamento non trovato.' }); return undefined; }
    let attempts = 0;
    let timer;
    const check = async () => {
      attempts += 1;
      try {
        const billing = await syncCheckout(sessionId);
        setBilling(billing);
        if (billing.active) {
          setState({ phase: 'done', message: '' });
          timer = setTimeout(() => navigate('/studio', { replace: true }), 1500);
          return;
        }
      } catch (error) {
        setState({ phase: 'error', message: errorMessage(error, 'Verifica del pagamento non riuscita.') });
        return;
      }
      // Stripe can take a few seconds to confirm the first invoice
      if (attempts < 10) timer = setTimeout(check, 2000);
      else setState({ phase: 'error', message: 'Il pagamento non risulta ancora confermato. Riprova tra poco dalla pagina Account.' });
    };
    check();
    return () => clearTimeout(timer);
  }, [params, navigate, setBilling]);

  return (
    <div className="app-shell max-w-[520px] text-center fade-in" data-testid="checkout-result">
      {state.phase === 'checking' && (<><Loader2 className="spin text-[var(--pink)] mx-auto mb-4" size={36} /><h1 className="text-2xl font-extrabold">Sto confermando il pagamento...</h1></>)}
      {state.phase === 'done' && (<><CheckCircle2 className="text-[var(--pink)] mx-auto mb-4" size={40} /><h1 className="text-2xl font-extrabold">Abbonamento attivo, benvenuta!</h1></>)}
      {state.phase === 'error' && (<><h1 className="text-2xl font-extrabold mb-3">Qualcosa non torna</h1><p className="text-[var(--muted)] mb-6">{state.message}</p><Link to="/account" className="btn-ghost">Vai all'account</Link></>)}
    </div>
  );
}
