import React, { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { ChevronLeft, Copy, Heart, Instagram, Loader2, Unplug } from 'lucide-react';
import { connectInstagram, disconnectInstagram, errorMessage, getInstagramStatus } from '../../api';
import { AdminGuard } from '../../components/blog/AdminGuard';

// Esito del ritorno da Instagram (/api/integrations/instagram/callback → ?instagram=...)
const RESULTS = {
  ok: ['success', 'Instagram collegato'],
  annullato: ['info', 'Collegamento annullato'],
  errore: ['error', 'Collegamento non riuscito: riprova (i dettagli sono nei log del server)'],
};

const Card = ({ icon: Icon, title, children }) => (
  <div className="p-6 rounded-lg bg-white border border-[#E5E0D8] mb-5">
    <div className="flex items-center gap-3 mb-4">
      <div className="w-10 h-10 rounded-full bg-[#F4F1EA] flex items-center justify-center"><Icon size={18} strokeWidth={1.5} className="text-[#8C6A5D]" /></div>
      <h2 className="text-lg font-semibold text-[#2C2A29]">{title}</h2>
    </div>
    {children}
  </div>
);

function InstagramCard() {
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => getInstagramStatus().then(setStatus).catch(() => toast.error('Stato di Instagram non disponibile')), []);
  useEffect(() => { load(); }, [load]);

  const connect = async () => {
    setBusy(true);
    try {
      const { url } = await connectInstagram();
      window.location.href = url; // pagina di autorizzazione di Instagram
    } catch (error) {
      toast.error(errorMessage(error, 'Collegamento non avviato'));
      setBusy(false);
    }
  };
  const disconnect = async () => {
    if (!window.confirm('Scollegare Instagram? I post già pubblicati restano su Instagram.')) return;
    setBusy(true);
    try { await disconnectInstagram(); toast.success('Instagram scollegato'); await load(); }
    catch (error) { toast.error(errorMessage(error, 'Operazione non riuscita')); }
    finally { setBusy(false); }
  };
  const copy = () => navigator.clipboard?.writeText(status.redirect_uri).then(() => toast.success('Indirizzo copiato'));

  if (!status) return <Card icon={Instagram} title="Instagram"><Loader2 className="spin text-[#8C6A5D]" size={20} /></Card>;

  return (
    <Card icon={Instagram} title="Instagram">
      {!status.configured ? (
        <div className="text-sm text-[#5C5A58] space-y-3">
          <p>App Meta non configurata: aggiungi <code>INSTAGRAM_APP_ID</code> e <code>INSTAGRAM_APP_SECRET</code> nelle variabili di Railway.</p>
          <p>Nell'app Meta registra questo indirizzo di reindirizzamento OAuth:</p>
        </div>
      ) : status.connected ? (
        <div className="text-sm text-[#5C5A58] space-y-1">
          <p>Collegato come <span className="font-semibold text-[#2C2A29]">@{status.username}</span>.</p>
          <p>Accesso valido fino al {new Date(status.expires_at).toLocaleDateString('it-IT')} (si rinnova da solo quando pubblichi).</p>
          <p>Pubblica le foto dalla scheda <Link to="/admin" className="text-[#8C6A5D] underline">Pubblicati</Link>.</p>
        </div>
      ) : (
        <p className="text-sm text-[#5C5A58]">Collega l'account Instagram professionale di Camilla per pubblicare i post del diario.</p>
      )}

      {!status.connected && (
        <button onClick={copy} className="mt-3 w-full flex items-center justify-between gap-2 px-3 py-2 rounded-md bg-[#F4F1EA] text-xs text-[#5C5A58] font-mono text-left break-all">
          {status.redirect_uri} <Copy size={14} className="flex-shrink-0" />
        </button>
      )}

      <div className="mt-5">
        {status.connected ? (
          <button onClick={disconnect} disabled={busy} className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full border border-[#D17A58] text-[#D17A58] text-sm font-semibold disabled:opacity-50">
            <Unplug size={16} strokeWidth={1.5} /> Scollega
          </button>
        ) : (
          <button onClick={connect} disabled={busy || !status.configured} className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-[#8C6A5D] text-white text-sm font-semibold disabled:opacity-50">
            {busy ? <Loader2 className="spin" size={16} /> : <Instagram size={16} strokeWidth={1.5} />} Collega Instagram
          </button>
        )}
      </div>
    </Card>
  );
}

function Connections() {
  const [params, setParams] = useSearchParams();
  useEffect(() => {
    document.title = 'Collegamenti · Camilla';
    const result = RESULTS[params.get('instagram')];
    if (result) {
      toast[result[0]](result[1]);
      setParams({}, { replace: true });
    }
  }, [params, setParams]);

  return (
    <div className="blog-root">
      <div className="max-w-xl mx-auto px-4 sm:px-10 py-10">
        <Link to="/admin" className="inline-flex items-center gap-1.5 text-sm text-[#5C5A58] hover:text-[#2C2A29] mb-6"><ChevronLeft size={16} /> Pannello Admin</Link>
        <h1 className="font-blog-serif text-4xl font-light text-[#2C2A29] mb-8">Collegamenti</h1>
        <InstagramCard />
        <Card icon={Heart} title="Fanvue">
          <p className="text-sm text-[#5C5A58]">In arrivo.</p>
        </Card>
      </div>
    </div>
  );
}

export default function AdminConnections() {
  return <AdminGuard><Connections /></AdminGuard>;
}
