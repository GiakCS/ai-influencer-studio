import React, { useState } from 'react';
import { FolderDown, Loader2, Play, Video, X } from 'lucide-react';
import { coverUrl, mediaUrl, photoUrl } from '../api';
import { toast } from 'sonner';

const saveBlob = async (directory, filename, url) => {
  const response = await fetch(url, { credentials: 'same-origin' });
  if (!response.ok) throw new Error('File non disponibile');
  const handle = await directory.getFileHandle(filename, { create: true });
  const writable = await handle.createWritable();
  await writable.write(await response.blob());
  await writable.close();
};

const fallbackDownload = async (filename, url) => {
  const response = await fetch(url, { credentials: 'same-origin' });
  if (!response.ok) throw new Error('File non disponibile');
  const href = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = href;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(href);
};

export const GalleryModal = ({ character, mode, onClose, onPreview, onGenerateVideo }) => {
  const [duration, setDuration] = useState(3);
  const [saving, setSaving] = useState(false);
  const safeName = character.name.replace(/[^a-z0-9]+/gi, '_');
  const photos = character.photos || [];
  const media = character.media || photos;

  const saveLocal = async () => {
    setSaving(true);
    const files = [
      { name: `00_${safeName}_copertina.jpg`, url: coverUrl(character.id) },
      ...media.map((item, index) => ({
        name: `${String(index + 1).padStart(2, '0')}_${safeName}.${item.kind === 'video' ? 'mp4' : 'jpg'}`,
        url: mediaUrl(item),
      })),
    ];
    try {
      if (window.showDirectoryPicker) {
        const directory = await window.showDirectoryPicker({ id: 'influencer-studio-local-save', mode: 'readwrite' });
        for (const file of files) await saveBlob(directory, file.name, file.url);
        toast.success(`${files.length} file salvati nella cartella ${directory.name}`);
      } else {
        for (const file of files) await fallbackDownload(file.name, file.url);
        toast.success(`${files.length} file inviati ai download locali`);
      }
    } catch (error) {
      if (error?.name !== 'AbortError') toast.error('Salvataggio locale non riuscito');
    } finally {
      setSaving(false);
    }
  };

  const selectPhoto = (photo) => {
    if (mode === 'video') onGenerateVideo(photo.id, duration);
    else onPreview(photo);
  };

  return (
    <div className="fixed inset-0 z-40 bg-[var(--bg)] overflow-y-auto" data-testid="gallery-modal">
      <div className="app-shell py-6">
        <div className="flex items-start justify-between gap-4 mb-5 sticky top-0 bg-[var(--bg)] py-3 z-10">
          <div>
            <h2 className="text-xl font-extrabold">{mode === 'video' ? 'Scegli la foto di partenza' : `Galleria · ${character.name}`}</h2>
            {mode === 'video' && <p className="text-sm text-[var(--muted)] mt-1">Il video parte subito quando tocchi una foto.</p>}
          </div>
          <button onClick={onClose} className="card-surface w-11 h-11 rounded-xl flex items-center justify-center flex-shrink-0" data-testid="gallery-close-button" aria-label="Chiudi galleria">
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        {mode === 'video' ? (
          <div className="card-surface rounded-2xl p-4 mb-5" data-testid="video-duration-control">
            <p className="text-sm font-semibold mb-3">Durata dello short</p>
            <div className="grid grid-cols-2 gap-2">
              {[3, 5].map((seconds) => (
                <button
                  key={seconds}
                  onClick={() => setDuration(seconds)}
                  className={`rounded-xl py-3 font-bold border transition-colors ${duration === seconds ? 'gradient-brand border-transparent text-white' : 'bg-[var(--card-2)] border-[var(--border)] text-[var(--muted)]'}`}
                  data-testid={`video-duration-${seconds}-button`}
                  aria-pressed={duration === seconds}
                >
                  {seconds} secondi
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mb-5">
            <button onClick={saveLocal} disabled={saving} className="w-full gradient-brand text-white font-semibold py-3.5 rounded-xl flex items-center justify-center gap-2 disabled:opacity-60" data-testid="save-local-button">
              {saving ? <Loader2 className="spin" size={18} aria-hidden="true" /> : <FolderDown size={18} aria-hidden="true" />}
              {saving ? 'Salvataggio in corso...' : 'Salva in Locale'}
            </button>
            <p className="text-xs text-[var(--muted)] mt-2" data-testid="local-save-path">Il browser ti chiederà in quale cartella salvare (ad esempio OneDrive › Immagini).</p>
          </div>
        )}

        {(mode === 'video' ? photos : media).length ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3" data-testid="mixed-media-gallery">
            {(mode === 'video' ? photos : media).map((item) => (
              <button
                key={item.id}
                onClick={() => selectPhoto(item)}
                className="relative rounded-xl overflow-hidden card-surface aspect-[3/4] group text-left"
                data-testid={`${mode === 'video' ? 'video-source-photo' : `gallery-${item.kind || 'photo'}`}-${item.id}`}
                aria-label={mode === 'video' ? 'Usa questa foto per il video' : `Apri ${item.kind === 'video' ? 'video' : 'foto'}`}
              >
                {item.kind === 'video' ? (
                  <>
                    <video src={mediaUrl(item)} preload="metadata" muted playsInline className="w-full h-full object-cover" />
                    <span className="absolute inset-0 flex items-center justify-center bg-black/20"><Play size={34} className="text-white fill-white" aria-hidden="true" /></span>
                    <span className="absolute left-2 bottom-2 px-2 py-1 rounded-md bg-black/70 text-xs font-bold flex items-center gap-1"><Video size={12} aria-hidden="true" /> {item.duration}s</span>
                  </>
                ) : (
                  <img src={photoUrl(item.id)} alt="Foto della galleria" className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-300" />
                )}
              </button>
            ))}
          </div>
        ) : (
          <p className="text-center text-[var(--muted)] py-16" data-testid="empty-gallery-message">Nessuna foto disponibile.</p>
        )}
      </div>
    </div>
  );
};