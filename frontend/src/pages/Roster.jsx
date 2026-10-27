import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Settings, Lock, Trash2, Plus, Camera, Loader2, X } from 'lucide-react';
import { listCharacters, deleteCharacter, coverUrl } from '../api';
import { useAuth } from '../context/AuthContext';

const Roster = () => {
  const navigate = useNavigate();
  const { lock } = useAuth();
  const [chars, setChars] = useState([]);
  const [max, setMax] = useState(10);
  const [loading, setLoading] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [confirmId, setConfirmId] = useState(null);

  const load = async () => {
    try {
      const data = await listCharacters();
      setChars(data.characters || []);
      setMax(data.max || 10);
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const doDelete = async (id) => {
    setConfirmId(null);
    await deleteCharacter(id);
    load();
  };

  const full = chars.length >= max;

  return (
    <div className="app-shell py-7">
      <div className="flex items-start justify-between mb-1">
        <div>
          <h1 className="text-2xl font-extrabold">Il tuo roster</h1>
          <p className="text-[11px] font-bold tracking-[0.22em] gradient-text mt-1">AI INFLUENCER STUDIO</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setSettingsOpen(true)} className="card-surface w-11 h-11 rounded-2xl flex items-center justify-center hover:bg-[var(--card-2)] transition-colors" data-testid="open-settings-button" aria-label="Apri impostazioni">
            <Settings size={18} className="text-[var(--muted)]" />
          </button>
          <button onClick={lock} className="card-surface w-11 h-11 rounded-2xl flex items-center justify-center hover:bg-[var(--card-2)] transition-colors" data-testid="lock-studio-button" aria-label="Blocca studio">
            <Lock size={18} className="text-[var(--muted)]" />
          </button>
        </div>
      </div>
      <p className="text-[11px] font-bold tracking-[0.18em] text-[var(--muted)] mt-4 mb-5">
        {chars.length} / {max} PERSONAGGI · STUDIO PRIVATO
      </p>

      {loading ? (
        <div className="flex justify-center py-20"><Loader2 className="spin text-[var(--pink)]" size={30} /></div>
      ) : (
        <div className="flex flex-col gap-4">
          {chars.map((c) => (
            <div key={c.id} onClick={() => navigate(`/character/${c.id}`)}
              className="relative rounded-3xl overflow-hidden cursor-pointer group card-surface fade-in" data-testid={`character-card-${c.id}`}>
              <div className="h-52 w-full overflow-hidden bg-[var(--card-2)]">
                <img src={coverUrl(c.id)} alt={c.name} className="w-full h-full object-cover object-top group-hover:scale-105 transition-transform duration-500" />
              </div>
              <button onClick={(e) => { e.stopPropagation(); setConfirmId(c.id); }}
                className="absolute top-3 right-3 w-10 h-10 rounded-full bg-black/45 backdrop-blur flex items-center justify-center hover:bg-[var(--pink)] transition-colors" data-testid={`delete-character-${c.id}-button`} aria-label={`Elimina ${c.name}`}>
                <Trash2 size={17} className="text-white" />
              </button>
              <div className="absolute bottom-0 left-0 right-0 p-4 bg-gradient-to-t from-black/85 via-black/50 to-transparent pt-14">
                <h3 className="text-xl font-bold">{c.name}</h3>
                <p className="text-sm text-white/80">{c.age} anni · {c.niche}</p>
                <p className="text-[13px] font-semibold gradient-text mt-1">{c.photo_count} foto</p>
              </div>
            </div>
          ))}

          {!full && (
            <button onClick={() => navigate('/create')}
              className="rounded-3xl border-2 border-dashed border-[var(--border)] h-40 flex flex-col items-center justify-center gap-2 text-[var(--muted)] hover:border-[var(--pink)] hover:text-[var(--pink)] transition-colors" data-testid="create-character-button">
              <div className="gradient-brand w-12 h-12 rounded-2xl flex items-center justify-center"><Plus className="text-white" size={24} /></div>
              <span className="font-semibold">Crea nuovo personaggio</span>
            </button>
          )}
        </div>
      )}

      <p className="text-center text-[var(--muted)] text-xs mt-8">
        {full ? 'Tutti gli spazi sono occupati. I tuoi profili sono salvati.' : `Puoi salvare fino a ${max} personaggi. I tuoi profili sono salvati.`}
      </p>

      {settingsOpen && (
        <div className="fixed inset-0 z-40 bg-black/70 flex items-end sm:items-center justify-center p-4" onClick={() => setSettingsOpen(false)}>
          <div className="card-surface rounded-3xl w-full max-w-[440px] p-6 fade-in" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold">Impostazioni studio</h3>
              <button onClick={() => setSettingsOpen(false)} className="text-[var(--muted)]" data-testid="close-settings-button" aria-label="Chiudi impostazioni"><X size={20} /></button>
            </div>
            <div className="flex items-center gap-3 mb-4 text-sm text-[var(--muted)]">
              <Camera size={18} className="text-[var(--pink)]" />
              <span>Studio privato · solo contenuti SFW · nessun post automatico</span>
            </div>
            <button onClick={() => { setSettingsOpen(false); lock(); }}
              className="w-full gradient-brand text-white font-semibold py-3 rounded-2xl" data-testid="settings-lock-studio-button">Blocca studio</button>
          </div>
        </div>
      )}

      {confirmId && (
        <div className="fixed inset-0 z-40 bg-black/70 flex items-center justify-center p-4" onClick={() => setConfirmId(null)}>
          <div className="card-surface rounded-3xl w-full max-w-[400px] p-6 fade-in" onClick={(e) => e.stopPropagation()}>
            <h3 className="text-lg font-bold mb-2">Eliminare il personaggio?</h3>
            <p className="text-sm text-[var(--muted)] mb-5">Verranno rimosse anche tutte le foto generate. L'azione non è reversibile.</p>
            <div className="flex gap-3">
              <button onClick={() => setConfirmId(null)} className="flex-1 card-surface py-3 rounded-2xl font-semibold hover:bg-[var(--card-2)]" data-testid="cancel-delete-character-button">Annulla</button>
              <button onClick={() => doDelete(confirmId)} className="flex-1 bg-[var(--pink)] text-white py-3 rounded-2xl font-semibold" data-testid="confirm-delete-character-button">Elimina</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default Roster;
