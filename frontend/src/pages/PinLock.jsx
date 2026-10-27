import React, { useState, useCallback, useEffect } from 'react';
import { Lock, Delete } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const PinLock = () => {
  const { tryUnlock } = useAuth();
  const [code, setCode] = useState('');
  const [error, setError] = useState(false);

  const submit = useCallback((full) => {
    const ok = tryUnlock(full);
    if (!ok) {
      setError(true);
      setTimeout(() => { setError(false); setCode(''); }, 500);
    }
  }, [tryUnlock]);

  const press = (d) => {
    if (error) return;
    setCode((prev) => {
      if (prev.length >= 4) return prev;
      const next = prev + d;
      if (next.length === 4) setTimeout(() => submit(next), 120);
      return next;
    });
  };

  const back = () => setCode((p) => p.slice(0, -1));

  useEffect(() => {
    const onKey = (e) => {
      if (e.key >= '0' && e.key <= '9') press(e.key);
      else if (e.key === 'Backspace') back();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  const keys = ['1','2','3','4','5','6','7','8','9'];

  return (
    <div className="app-shell flex flex-col items-center justify-center text-center">
      <div className="gradient-brand w-[76px] h-[76px] rounded-3xl flex items-center justify-center shadow-lg shadow-fuchsia-900/40 mb-5">
        <Lock className="text-white" size={30} />
      </div>
      <p className="text-[12px] font-bold tracking-[0.25em] gradient-text mb-2">INFLUENCER STUDIO</p>
      <h1 className="text-3xl font-extrabold mb-2">Bentornato nel tuo studio</h1>
      <p className="text-[var(--muted)] text-sm mb-7">Inserisci il codice a 4 cifre per accedere.</p>

      <div className={`flex gap-4 mb-9 ${error ? 'shake' : ''}`} data-testid="pin-status">
        {[0,1,2,3].map((i) => (
          <div key={i}
            className="pin-dot w-4 h-4 rounded-full border-2"
            style={{
              borderColor: error ? '#ff5470' : (code.length > i ? '#ff2fb0' : '#4a3560'),
              background: code.length > i ? (error ? '#ff5470' : '#ff2fb0') : 'transparent',
            }} />
        ))}
      </div>

      <div className="grid grid-cols-3 gap-3 w-full max-w-[300px]">
        {keys.map((k) => (
          <button key={k} onClick={() => press(k)}
            className="btn-key card-surface h-[70px] rounded-2xl text-2xl font-semibold hover:bg-[var(--card-2)]" data-testid={`pin-key-${k}`}>
            {k}
          </button>
        ))}
        <div />
        <button onClick={() => press('0')}
          className="btn-key card-surface h-[70px] rounded-2xl text-2xl font-semibold hover:bg-[var(--card-2)]" data-testid="pin-key-0">0</button>
        <button onClick={back}
          className="btn-key card-surface h-[70px] rounded-2xl flex items-center justify-center hover:bg-[var(--card-2)]" data-testid="pin-backspace-button" aria-label="Cancella ultima cifra">
          <Delete size={22} />
        </button>
      </div>

      <p className="text-[var(--muted)] text-xs mt-8">Accesso privato · Solo contenuti SFW · Nessun post automatico</p>
    </div>
  );
};

export default PinLock;
