import React, { useState } from 'react';
import { toast } from 'sonner';
import { Instagram, Loader2 } from 'lucide-react';
import { blogInstagramPhotoUrl } from '../../api';

// Niente API Meta: il telefono apre il menu di condivisione con la foto già in 4:5,
// il computer la scarica. La didascalia va negli appunti perché Instagram ignora il testo condiviso.
const AI_LABEL_HINT = "In Instagram incolla la didascalia e attiva l'etichetta IA (Impostazioni avanzate).";

const isPhone = () => window.matchMedia?.('(pointer: coarse)').matches;

const download = (file) => {
  const url = URL.createObjectURL(file);
  const link = Object.assign(document.createElement('a'), { href: url, download: file.name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

const openShareSheet = async (file) => {
  try {
    await navigator.share({ files: [file] });
  } catch (error) {
    if (error?.name === 'AbortError') return; // l'utente ha chiuso il menu
    if (error?.name !== 'NotAllowedError') throw error;
    // Safari concede la condivisione solo subito dopo un tocco: se il download della foto
    // è stato lento serve un secondo tocco, che il pulsante del toast fornisce
    toast('Foto pronta', {
      description: AI_LABEL_HINT,
      action: { label: 'Condividi', onClick: () => navigator.share({ files: [file] }).catch(() => {}) },
      duration: 15000,
    });
  }
};

export function InstagramShareButton({ post }) {
  const [busy, setBusy] = useState(false);

  const share = async () => {
    setBusy(true);
    // Subito, dentro il clic: alcuni browser permettono di scrivere negli appunti solo lì
    const copied = navigator.clipboard?.writeText(post.caption).then(() => true, () => false) ?? Promise.resolve(false);
    try {
      const response = await fetch(blogInstagramPhotoUrl(post.id), { credentials: 'same-origin' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const file = new File([await response.blob()], `instagram-${post.id}.jpg`, { type: 'image/jpeg' });
      const captionNote = (await copied) ? 'Didascalia copiata.' : 'Copia la didascalia a mano.';

      if (isPhone() && navigator.canShare?.({ files: [file] })) {
        toast.success(captionNote, { description: AI_LABEL_HINT });
        await openShareSheet(file);
      } else {
        download(file);
        toast.success(`Foto scaricata. ${captionNote}`, { description: AI_LABEL_HINT });
      }
    } catch {
      toast.error('Foto per Instagram non disponibile, riprova');
    } finally {
      setBusy(false);
    }
  };

  return (
    <button onClick={share} disabled={busy}
      className="inline-flex items-center gap-1 text-xs font-semibold text-[#5C5A58] hover:text-[#2C2A29] disabled:opacity-50">
      {busy ? <Loader2 className="spin" size={12} /> : <Instagram size={12} />} Instagram
    </button>
  );
}
