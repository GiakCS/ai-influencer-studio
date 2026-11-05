import React from 'react';
import { Flame, ImagePlus, Loader2, Smile, Sparkles, Video } from 'lucide-react';

const STYLES = [
  { value: 'standard', label: 'Standard', Icon: Smile },
  { value: 'sexy', label: 'Sexy', Icon: Flame },
];

export const GenerationControls = ({
  generating,
  videoGenerating,
  done,
  total,
  theme,
  onThemeChange,
  style,
  onStyleChange,
  onGeneratePhotos,
  onOpenVideoPicker,
}) => (
  <section className="card-surface rounded-2xl p-5 mb-6 fade-in" data-testid="generation-controls">
    <div className="flex items-center gap-2 mb-1">
      <ImagePlus size={18} className="text-[var(--pink)]" aria-hidden="true" />
      <h2 className="text-lg font-bold">Genera nuove foto</h2>
    </div>
    <p className="text-sm text-[var(--muted)] mb-4">Scegli lo stile, scrivi il tema, poi scegli quante foto creare.</p>
    <div className="grid grid-cols-2 gap-2 mb-2" role="group" aria-label="Stile di foto e video" data-testid="style-control">
      {STYLES.map(({ value, label, Icon }) => (
        <button
          key={value}
          onClick={() => onStyleChange(value)}
          disabled={generating}
          className={`rounded-xl py-3 font-bold border flex items-center justify-center gap-2 transition-colors disabled:opacity-50 ${style === value ? 'gradient-brand border-transparent text-white' : 'bg-[var(--card-2)] border-[var(--border)] text-[var(--muted)]'}`}
          data-testid={`style-${value}-button`}
          aria-pressed={style === value}
        >
          <Icon size={17} aria-hidden="true" /> {label}
        </button>
      ))}
    </div>
    <p className="text-xs text-[var(--muted)] mb-4" data-testid="style-hint">
      {style === 'sexy'
        ? 'Sguardo e pose seducenti, outfit aderenti. Mai nudo né contenuti espliciti. Vale anche per i video.'
        : 'Foto spontanee da smartphone, stile Instagram. Vale anche per i video.'}
    </p>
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