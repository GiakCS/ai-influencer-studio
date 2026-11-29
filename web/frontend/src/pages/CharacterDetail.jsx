import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronLeft, ImageUp, Images, Info, Loader2, Play, Video, X } from 'lucide-react';
import { useNavigate, useParams } from 'react-router-dom';
import { toast } from 'sonner';
import { coverUrl, errorMessage, generatePhotos, generateVideo, getCharacter, mediaUrl, replaceCover } from '../api';
import { GalleryModal } from '../components/GalleryModal';
import { GenerationControls } from '../components/GenerationControls';
import { useAuth } from '../context/AuthContext';

const VIDEO_STATUS_LABELS = {
  submitting: 'Invio della foto al servizio video...',
  queued: 'In coda presso il servizio video...',
  processing: 'Animazione in corso, di solito 1-3 minuti...',
  downloading: 'Quasi pronto, salvataggio del video...',
};

const IdentityRow = ({ label, value }) => (
  <div className="flex justify-between py-3 border-b border-[var(--border)] last:border-0">
    <span className="text-[var(--muted)] text-sm">{label}</span>
    <span className="text-sm font-semibold text-right max-w-[60%]">{value}</span>
  </div>
);

export default function CharacterDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { refresh } = useAuth();
  const pollRef = useRef(null);
  const [character, setCharacter] = useState(null);
  const [galleryMode, setGalleryMode] = useState(null);
  const coverInputRef = useRef(null);
  const [coverVersion, setCoverVersion] = useState('');
  const [coverUploading, setCoverUploading] = useState(false);

  // La cover è il riferimento del volto per tutte le foto future (Studio e blog)
  const onCoverSelected = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setCoverUploading(true);
    try {
      const result = await replaceCover(id, file);
      setCoverVersion(result.cover_version);
      toast.success('Cover sostituita: le prossime foto useranno questo volto');
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setCoverUploading(false);
    }
  };
  const [lightbox, setLightbox] = useState(null);
  const [theme, setTheme] = useState('');
  const [style, setStyle] = useState('standard');

  const load = useCallback(async () => {
    try {
      const data = await getCharacter(id);
      setCharacter(data);
      return data;
    } catch {
      toast.error('Personaggio non trovato');
      navigate('/studio');
      return null;
    }
  }, [id, navigate]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (character?.batch_generating || character?.video_generating) {
      pollRef.current = setInterval(load, 3000);
      return () => clearInterval(pollRef.current);
    }
    if (pollRef.current) clearInterval(pollRef.current);
    return undefined;
  }, [character?.batch_generating, character?.video_generating, load]);

  useEffect(() => {
    if (character?.video_error) { toast.error(character.video_error); refresh(); }
  }, [character?.video_error, refresh]);

  const wasGenerating = useRef(false);
  useEffect(() => {
    if (!character) return;
    if (wasGenerating.current && !character.batch_generating) {
      if (character.batch_failed > 0) toast.error(`${character.batch_failed} foto non generate su ${character.batch_total}: non ti sono state conteggiate.`);
      refresh();
    }
    wasGenerating.current = character.batch_generating;
  }, [character]);

  const startPhotos = async (count) => {
    if (theme.trim().length < 3) {
      toast.error('Scrivi un tema di almeno 3 caratteri');
      document.querySelector('[data-testid="photo-theme-input"]')?.focus();
      return;
    }
    try {
      await generatePhotos(id, count, theme.trim(), style);
      setCharacter((current) => ({ ...current, batch_generating: true, batch_done: 0, batch_total: count, batch_theme: theme.trim() }));
      toast.success(`Generazione di ${count} ${count === 1 ? 'foto avviata' : 'foto avviate'}`);
      refresh();
    } catch (error) {
      toast.error(errorMessage(error, 'Generazione foto non avviata'));
    }
  };

  const startVideo = async (photoId, duration) => {
    setGalleryMode(null);
    try {
      await generateVideo(id, photoId, duration, style);
      setCharacter((current) => ({ ...current, video_generating: true, video_error: null, video_source_photo_id: photoId }));
      toast.success(`Creazione dello short da ${duration} secondi avviata`);
      refresh();
    } catch (error) {
      toast.error(errorMessage(error, 'Generazione video non avviata'));
    }
  };

  if (!character) {
    return <div className="app-shell flex justify-center py-24" data-testid="character-loading"><Loader2 className="spin text-[var(--pink)]" size={30} /></div>;
  }

  const latest = (character.media || character.photos || []).slice(0, 12);
  return (
    <div className="app-shell pb-10">
      <header className="flex items-center gap-3 mb-5">
        <button onClick={() => navigate('/studio')} className="card-surface w-11 h-11 rounded-xl flex items-center justify-center hover:bg-[var(--card-2)]" data-testid="back-to-roster-button" aria-label="Torna al roster">
          <ChevronLeft size={20} aria-hidden="true" />
        </button>
        <div>
          <h1 className="text-2xl font-extrabold leading-tight" data-testid="character-name">{character.name}</h1>
          <p className="text-sm text-[var(--muted)]" data-testid="character-summary">{character.age} anni · {character.niche}</p>
        </div>
      </header>

      <div className="grid lg:grid-cols-[380px_1fr] gap-8 items-start">
      <aside className="lg:sticky lg:top-24">
      <div className="relative rounded-2xl overflow-hidden mb-5 card-surface aspect-[4/5]">
        <img src={coverUrl(character.id, coverVersion)} alt={character.name} className="w-full h-full object-cover object-top" data-testid="character-cover-image" />
        <div className="absolute bottom-3 left-3 px-3 py-1.5 rounded-full bg-black/70 backdrop-blur text-[11px] font-bold tracking-widest" data-testid="character-media-count">
          {character.photo_count} FOTO · {character.video_count || 0} VIDEO
        </div>
      </div>
      <input ref={coverInputRef} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={onCoverSelected} data-testid="cover-file-input" />
      <button onClick={() => coverInputRef.current?.click()} disabled={coverUploading} className="w-full card-surface rounded-xl py-3 mb-5 text-sm font-bold flex items-center justify-center gap-2 hover:bg-[var(--card-2)] transition-colors disabled:opacity-60" data-testid="replace-cover-button">
        {coverUploading ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <ImageUp size={16} className="text-[var(--pink)]" aria-hidden="true" />}
        {coverUploading ? 'Caricamento...' : 'Sostituisci cover'}
      </button>
      <p className="text-xs text-[var(--muted)] -mt-3 mb-5">Usa un ritratto vero: frontale, ben illuminato, solo il viso del personaggio. Diventa il riferimento del volto per le foto future.</p>

      </aside>
      <div className="min-w-0">
      <button onClick={() => setGalleryMode('browse')} className="w-full card-surface rounded-xl py-4 font-bold mb-5 flex items-center justify-center gap-2 hover:bg-[var(--card-2)] transition-colors" data-testid="open-gallery-button">
        <Images size={18} className="text-[var(--pink)]" aria-hidden="true" /> <span className="gradient-text">Galleria ({(character.media || []).length})</span>
      </button>

      {latest.length > 0 && (
        <section className="mb-6" data-testid="latest-media-section">
          <h2 className="text-lg font-bold mb-3">Gli ultimi contenuti</h2>
          <div className="flex gap-3 overflow-x-auto pb-2 -mx-1 px-1">
            {latest.map((item) => (
              <button key={item.id} onClick={() => setLightbox(item)} className="relative w-28 h-40 rounded-xl overflow-hidden flex-shrink-0 card-surface" data-testid={`latest-${item.kind}-${item.id}`} aria-label={`Apri ${item.kind === 'video' ? 'video' : 'foto'}`}>
                {item.kind === 'video' ? (
                  <><video src={mediaUrl(item)} muted playsInline preload="metadata" className="w-full h-full object-cover" /><Play size={25} className="absolute inset-0 m-auto text-white fill-white" aria-hidden="true" /></>
                ) : <img src={mediaUrl(item)} alt="Ultimo scatto" className="w-full h-full object-cover" />}
              </button>
            ))}
          </div>
        </section>
      )}

      <GenerationControls
        generating={character.batch_generating}
        videoGenerating={character.video_generating}
        done={character.batch_done || 0}
        total={character.batch_total || 1}
        theme={theme}
        onThemeChange={setTheme}
        style={style}
        onStyleChange={setStyle}
        onGeneratePhotos={startPhotos}
        onOpenVideoPicker={() => setGalleryMode('video')}
      />

      {character.video_generating && (
        <div className="card-surface border-[var(--pink)] rounded-2xl p-4 mb-6 flex items-center gap-3 fade-in" data-testid="video-generation-progress">
          <Loader2 className="spin text-[var(--pink)]" size={22} aria-hidden="true" />
          <div><p className="font-semibold">Short video in creazione</p><p className="text-sm text-[var(--muted)]" data-testid="video-generation-status">{VIDEO_STATUS_LABELS[character.video_status] || 'Verrà aggiunto automaticamente alla galleria.'}</p></div>
        </div>
      )}

      <section className="mb-6">
        <h2 className="text-lg font-bold mb-1">La sua identità</h2>
        <div className="card-surface rounded-2xl px-4 py-1 mt-3" data-testid="character-identity">
          <IdentityRow label="Etnia / look" value={character.ethnicity} />
          <IdentityRow label="Corporatura" value={character.body} />
          <IdentityRow label="Altezza" value={character.height} />
          <IdentityRow label="Capelli" value={character.hair} />
          <IdentityRow label="Occhi" value={character.eyes} />
          <IdentityRow label="Pelle" value={character.skin} />
          <IdentityRow label="Personalità" value={character.personality} />
          <IdentityRow label="Nicchia" value={character.niche} />
          <IdentityRow label="Estetica" value={character.aesthetic} />
        </div>
        <p className="text-xs text-[var(--muted)] mt-3 flex gap-2"><Info size={14} className="flex-shrink-0 mt-0.5" aria-hidden="true" /> Controlla sempre foto e video AI prima di pubblicarli.</p>
      </section>
      </div>
      </div>

      {galleryMode && <GalleryModal character={character} mode={galleryMode} onClose={() => setGalleryMode(null)} onPreview={setLightbox} onGenerateVideo={startVideo} />}
      {lightbox && (
        <div className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center p-4" onClick={() => setLightbox(null)} data-testid="media-lightbox">
          <button onClick={() => setLightbox(null)} className="absolute top-5 right-5 text-white/80" data-testid="lightbox-close-button" aria-label="Chiudi anteprima"><X size={26} aria-hidden="true" /></button>
          {lightbox.kind === 'video' ? (
            <video src={mediaUrl(lightbox)} controls autoPlay playsInline className="max-h-[90vh] max-w-full rounded-xl" onClick={(event) => event.stopPropagation()} data-testid="lightbox-video" />
          ) : (
            <img src={mediaUrl(lightbox)} alt="Anteprima completa" className="max-h-[90vh] max-w-full rounded-xl" onClick={(event) => event.stopPropagation()} data-testid="lightbox-photo" />
          )}
        </div>
      )}
    </div>
  );
}