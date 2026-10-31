import React from 'react';
import { ImagePlus, Loader2, Sparkles, Video } from 'lucide-react';

export const GenerationControls = ({
  generating,
  videoGenerating,
  done,
  total,
  theme,
  onThemeChange,
  onGeneratePhotos,
  onOpenVideoPicker,
}) => (
  <section className="card-surface rounded-2xl p-5 mb-6 fade-in" data-testid="generation-controls">
    <div className="flex items-center gap-2 mb-1">
      <ImagePlus size={18} className="text-[var(--pink)]" aria-hidden="true" />
      <h2 className="text-lg font-bold">Genera nuove foto</h2>
    </div>
    <p className="text-sm text-[var(--muted)] mb-4">Scrivi il tema, poi scegli quante foto creare.</p>
    <textarea
      value={theme}
      onChange={(event) => onThemeChange(event.target.value)}
      disabled={generating}
      rows={3}
      maxLength={600}
      placeholder="Es. Weekend a Capri, abito bianco, luce dorata e atmosfera elegante"
      className="w-full card-surface rounded-xl px-4 py-3 text-sm outline-none resize-none focus:border-[var(--pink)] transition-colors placeholder:text-[#665578]"
      data-testid="photo-theme-input"
      aria-label="Tema delle nuove foto"
    />
    <div className="grid grid-cols-3 gap-2 mt-3">
      {[1, 3, 5].map((count) => (
        <button
          key={count}
          onClick={() => onGeneratePhotos(count)}
          disabled={generating}
          className="card-surface rounded-xl py-3 font-bold hover:border-[var(--pink)] hover:text-[var(--pink)] transition-colors disabled:opacity-50"
          data-testid={`generate-${count}-photos-button`}
        >
          {generating ? <Loader2 size={17} className="spin mx-auto" aria-hidden="true" /> : `${count} foto`}
        </button>
      ))}
    </div>

    <div className="h-px bg-[var(--border)] my-5" />
    <button
      onClick={onOpenVideoPicker}
      disabled={videoGenerating}
      className="w-full gradient-brand text-white font-bold py-4 rounded-xl flex items-center justify-center gap-2 disabled:opacity-60"
      data-testid="generate-video-button"
    >
      {videoGenerating ? <Loader2 className="spin" size={20} aria-hidden="true" /> : <Video size={20} aria-hidden="true" />}
      {videoGenerating ? 'Creazione video in corso...' : 'Genera Video'}
    </button>

    {generating && (
      <div className="mt-5" data-testid="photo-generation-progress">
        <div className="flex items-center justify-between text-sm mb-2">
          <span className="font-semibold flex items-center gap-2"><Sparkles size={15} aria-hidden="true" /> Generazione in corso</span>
          <span className="text-[var(--muted)]" data-testid="photo-generation-count">{done}/{total}</span>
        </div>
        <div className="h-2 rounded-full bg-[var(--bg)] overflow-hidden">
          <div className="h-full gradient-brand transition-[width] duration-500" style={{ width: `${Math.round((done / total) * 100)}%` }} />
        </div>
      </div>
    )}
  </section>
);