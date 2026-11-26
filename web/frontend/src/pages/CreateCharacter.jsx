import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Sparkles, Loader2 } from 'lucide-react';
import { createCharacter, errorMessage } from '../api';
import { useAuth } from '../context/AuthContext';
import { toast } from 'sonner';

const FIELDS = [
  { key: 'name', label: 'Nome', placeholder: 'Es. Mary Land', type: 'text' },
  { key: 'age', label: 'Età', placeholder: '22', type: 'number' },
  { key: 'ethnicity', label: 'Etnia / look', placeholder: 'Italian', type: 'text' },
  { key: 'body', label: 'Corporatura', placeholder: 'slim athletic', type: 'text' },
  { key: 'height', label: 'Altezza', placeholder: '170 cm', type: 'text' },
  { key: 'hair', label: 'Capelli', placeholder: 'jet black · long straight', type: 'text' },
  { key: 'eyes', label: 'Occhi', placeholder: 'bright blue', type: 'text' },
  { key: 'skin', label: 'Pelle', placeholder: 'fair porcelain', type: 'text' },
  { key: 'personality', label: 'Personalità', placeholder: 'elegant, refined', type: 'text' },
  { key: 'niche', label: 'Nicchia', placeholder: 'swimsuit model', type: 'text' },
  { key: 'aesthetic', label: 'Estetica', placeholder: 'boho chic', type: 'text' },
];

const DEFAULTS = {
  name: '', age: '', ethnicity: 'Italian', body: 'slim athletic', height: '170 cm',
  hair: 'jet black · long straight', eyes: 'bright blue', skin: 'fair porcelain',
  personality: 'elegant, refined', niche: 'swimsuit model', aesthetic: 'boho chic',
};

const CreateCharacter = () => {
  const navigate = useNavigate();
  const { refresh } = useAuth();
  const [form, setForm] = useState(DEFAULTS);
  const [submitting, setSubmitting] = useState(false);

  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));

  const submit = async () => {
    if (!form.name.trim()) { toast.error('Inserisci un nome'); return; }
    if (!form.age || Number(form.age) < 18) { toast.error('L\'et\u00e0 deve essere almeno 18'); return; }
    setSubmitting(true);
    try {
      const c = await createCharacter({ ...form, age: Number(form.age) });
      toast.success('Modella creata! Generazione delle prime foto avviata.');
      refresh();
      navigate(`/studio/modella/${c.id}`);
    } catch (e) {
      toast.error(errorMessage(e, 'Errore durante la creazione'));
      setSubmitting(false);
    }
  };

  return (
    <div className="app-shell max-w-[860px] pb-28">
      <div className="flex items-center gap-3 mb-6">
        <button onClick={() => navigate('/studio')} className="card-surface w-11 h-11 rounded-2xl flex items-center justify-center hover:bg-[var(--card-2)]" data-testid="create-back-button" aria-label="Torna al roster">
          <ChevronLeft size={20} />
        </button>
        <div>
          <h1 className="text-2xl font-extrabold">Crea la modella</h1>
          <p className="text-[11px] font-bold tracking-[0.22em] gradient-text mt-0.5">CONFIGURAZIONE IDENTITÀ</p>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {FIELDS.map((f) => (
          <div key={f.key}>
            <label htmlFor={`field-${f.key}`} className="block text-[13px] font-semibold text-[var(--muted)] mb-1.5">{f.label}</label>
            <input
              id={`field-${f.key}`}
              type={f.type}
              value={form[f.key]}
              placeholder={f.placeholder}
              onChange={(e) => set(f.key, e.target.value)}
              min={f.type === 'number' ? 18 : undefined}
              max={f.type === 'number' ? 99 : undefined}
              maxLength={f.type === 'text' ? 120 : undefined}
              className="field"
              data-testid={`character-${f.key}-input`}
            />
          </div>
        ))}
      </div>

      <div className="fixed bottom-0 left-0 right-0 p-4 bg-gradient-to-t from-[var(--bg)] via-[var(--bg)] to-transparent">
        <div className="max-w-[820px] mx-auto">
          <button onClick={submit} disabled={submitting}
            className="w-full gradient-brand text-white font-bold py-4 rounded-2xl flex items-center justify-center gap-2 disabled:opacity-70 shadow-lg shadow-fuchsia-900/30" data-testid="create-character-submit-button">
            {submitting ? (<><Loader2 className="spin" size={20} /> Creazione della modella...</>) : (<><Sparkles size={20} /> Crea la modella e genera le prime foto</>)}
          </button>
        </div>
      </div>

      {submitting && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur flex flex-col items-center justify-center text-center px-8">
          <Loader2 className="spin text-[var(--pink)] mb-5" size={44} />
          <h3 className="text-xl font-bold mb-2">Sto creando {form.name || 'la modella'}...</h3>
          <p className="text-[var(--muted)] text-sm">Generazione del volto di riferimento in corso. Ci vuole qualche secondo.</p>
        </div>
      )}
    </div>
  );
};

export default CreateCharacter;
