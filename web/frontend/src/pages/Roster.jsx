import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2, Plus, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import { coverUrl, deleteCharacter, errorMessage, listCharacters } from '../api';
import { useAuth } from '../context/AuthContext';

export default function Roster() {
  const navigate = useNavigate();
  const { refresh } = useAuth();
  const [chars, setChars] = useState([]);
  const [max, setMax] = useState(10);
  const [loading, setLoading] = useState(true);
  const [confirmId, setConfirmId] = useState(null);

  const load = async () => {
    try {
      const data = await listCharacters();
      setChars(data.characters || []);
      setMax(data.max || 10);
    } catch (error) {
      toast.error(errorMessage(error, 'Impossibile caricare le modelle'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const doDelete = async (id) => {
    setConfirmId(null);
    try {
      await deleteCharacter(id);
      toast.success('Modella eliminata');
      load();
      refresh();
    } catch (error) {
      toast.error(errorMessage(error, 'Eliminazione non riuscita'));
    }
  };

  const full = chars.length >= max;
  return (
    <div className="app-shell">
      <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
        <div>
          <p className="text-[11px] font-bold tracking-[0.22em] gradient-text mb-1">AI INFLUENCER STUDIO</p>
          <h1 className="text-3xl font-extrabold">Il tuo roster</h1>
          <p className="text-sm text-[var(--muted)] mt-1" data-testid="roster-count">{chars.length} / {max} modelle</p>
        </div>
        {!full && (
          <button onClick={() => navigate('/studio/crea')} className="btn-primary" data-testid="create-character-button">
            <Plus size={18} aria-hidden="true" /> Nuova modella
          </button>
        )}
      </div>

      {loading ? (
        <div className="flex justify-center py-20"><Loader2 className="spin text-[var(--pink)]" size={30} /></div>
      ) : chars.length === 0 ? (
        <button onClick={() => navigate('/studio/crea')} className="w-full rounded-3xl border-2 border-dashed border-[var(--border)] py-20 flex flex-col items-center justify-center gap-3 text-[var(--muted)] hover:border-[var(--pink)] hover:text-[var(--pink)] transition-colors" data-testid="empty-roster-button">
          <span className="gradient-brand w-14 h-14 rounded-2xl flex items-center justify-center"><Plus className="text-white" size={26} aria-hidden="true" /></span>
          <span className="font-semibold text-lg">Crea la tua prima modella</span>
          <span className="text-sm">Ricevi subito una copertina e 10 foto stile smartphone.</span>
        </button>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {chars.map((c) => (
            <div key={c.id} role="button" tabIndex={0} onClick={() => navigate(`/studio/modella/${c.id}`)} onKeyDown={(e) => e.key === 'Enter' && navigate(`/studio/modella/${c.id}`)}
              className="relative rounded-3xl overflow-hidden cursor-pointer group card-surface fade-in" data-testid={`character-card-${c.id}`}>
              <div className="aspect-[4/5] w-full overflow-hidden bg-[var(--card-2)]">
                <img src={coverUrl(c.id)} alt={c.name} className="w-full h-full object-cover object-top group-hover:scale-105 transition-transform duration-500" />
              </div>
              <button onClick={(e) => { e.stopPropagation(); setConfirmId(c.id); }}
                className="absolute top-3 right-3 w-10 h-10 rounded-full bg-black/45 backdrop-blur flex items-center justify-center hover:bg-[var(--pink)] transition-colors" data-testid={`delete-character-${c.id}-button`} aria-label={`Elimina ${c.name}`}>
                <Trash2 size={17} className="text-white" aria-hidden="true" />
              </button>
              <div className="absolute bottom-0 left-0 right-0 p-4 bg-gradient-to-t from-black/85 via-black/50 to-transparent pt-14">
                <h3 className="text-xl font-bold">{c.name}</h3>
                <p className="text-sm text-white/80">{c.age} anni · {c.niche}</p>
                <p className="text-[13px] font-semibold gradient-text mt-1">
                  {c.photo_count} foto · {c.video_count} video{c.batch_generating ? ' · generazione in corso' : ''}
                </p>
              </div>
            </div>
          ))}
        </div>
      )}

      {confirmId && (
        <div className="fixed inset-0 z-40 bg-black/70 flex items-center justify-center p-4" onClick={() => setConfirmId(null)}>
          <div className="card-surface rounded-3xl w-full max-w-[400px] p-6 fade-in" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
            <h3 className="text-lg font-bold mb-2">Eliminare la modella?</h3>
            <p className="text-sm text-[var(--muted)] mb-5">Verranno rimossi anche tutte le foto e i video. L'azione non è reversibile.</p>
            <div className="flex gap-3">
              <button onClick={() => setConfirmId(null)} className="flex-1 btn-ghost" data-testid="cancel-delete-character-button">Annulla</button>
              <button onClick={() => doDelete(confirmId)} className="flex-1 bg-[var(--pink)] text-white py-3 rounded-2xl font-semibold" data-testid="confirm-delete-character-button">Elimina</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
