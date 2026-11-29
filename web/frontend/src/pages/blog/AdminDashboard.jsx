import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { Check, EyeOff, Instagram, Link2, Loader2, LogOut, Pencil, Settings, Sparkles, Trash2, Upload } from 'lucide-react';
import {
  blogAdminMediaUrl, deleteBlogPost, errorMessage, getBlogAllPosts, getBlogStatus, getInstagramStatus,
  publishBlogPost, publishToInstagram, triggerBlogGenerate, unpublishBlogPost, updateBlogPost, uploadBlogPost,
} from '../../api';
import { useAuth } from '../../context/AuthContext';
import { AdminGuard } from '../../components/blog/AdminGuard';

const InstagramAction = ({ post, connected, onDone }) => {
  const [busy, setBusy] = useState(false);
  if (post.instagram?.permalink) {
    return <a href={post.instagram.permalink} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-semibold text-[#8C6A5D] hover:underline"><Instagram size={12} /> Vedi su Instagram</a>;
  }
  if (post.instagram) return <span className="inline-flex items-center gap-1 text-xs text-[#A8B5A1]"><Instagram size={12} /> Su Instagram</span>;
  if (!connected) return null;
  const publish = async () => {
    if (!window.confirm('Pubblicare questa foto su Instagram? Verrà ritagliata in 4:5 e avrà l\'etichetta "Info AI".')) return;
    setBusy(true);
    try { await publishToInstagram(post.id); toast.success('Pubblicato su Instagram'); onDone(); }
    catch (error) { toast.error(errorMessage(error, 'Pubblicazione su Instagram non riuscita')); }
    finally { setBusy(false); }
  };
  return (
    <button onClick={publish} disabled={busy} className="inline-flex items-center gap-1 text-xs font-semibold px-3 py-1.5 rounded-full border border-[#8C6A5D] text-[#8C6A5D] disabled:opacity-50">
      {busy ? <Loader2 className="spin" size={12} /> : <Instagram size={12} strokeWidth={2} />} {busy ? 'Pubblicazione...' : 'Pubblica su Instagram'}
    </button>
  );
};

const PostRow = ({ post, igConnected, onInstagramDone, onPublish, onUnpublish, onDelete, onSaveCaption }) => {
  const [editing, setEditing] = useState(false);
  const [caption, setCaption] = useState(post.caption);
  const [busy, setBusy] = useState(false);
  const isDraft = post.status === 'draft';

  const save = async () => {
    setBusy(true);
    try { await onSaveCaption(post.id, caption); setEditing(false); } finally { setBusy(false); }
  };
  const remove = () => {
    // Conferma: l'eliminazione cancella anche la foto e non si può annullare
    if (window.confirm('Eliminare definitivamente questo post e la sua foto?')) onDelete(post.id);
  };

  return (
    <div className="flex gap-4 p-4 rounded-lg border border-[#E5E0D8] bg-white">
      <a href={blogAdminMediaUrl(post.image_id)} target="_blank" rel="noreferrer" className="w-24 h-24 sm:w-32 sm:h-32 rounded-lg overflow-hidden bg-[#F4F1EA] flex-shrink-0">
        <img src={blogAdminMediaUrl(post.image_id)} alt={post.caption} className="w-full h-full object-cover" loading="lazy" />
      </a>
      <div className="flex-1 min-w-0">
        {editing ? (
          <textarea value={caption} onChange={(e) => setCaption(e.target.value)} rows={3}
            className="w-full text-sm border border-[#E5E0D8] rounded-md p-2 focus:outline-none focus:ring-2 focus:ring-[#8C6A5D]/40" />
        ) : (
          <p className="text-sm text-[#2C2A29] leading-relaxed">{post.caption}</p>
        )}
        {post.scene && <p className="text-xs text-[#A8B5A1] mt-1 truncate" title={post.scene}>Scena: {post.scene}</p>}
        {!isDraft && post.published_at && <p className="text-xs text-[#A8B5A1] mt-1">Pubblicato il {new Date(post.published_at).toLocaleString('it-IT')}</p>}
        <div className="flex flex-wrap items-center gap-3 mt-3">
          {editing ? (
            <button onClick={save} disabled={busy} className="text-xs font-semibold text-[#8C6A5D] hover:underline disabled:opacity-50">{busy ? 'Salvataggio...' : 'Salva'}</button>
          ) : (
            <button onClick={() => setEditing(true)} className="inline-flex items-center gap-1 text-xs font-semibold text-[#5C5A58] hover:text-[#2C2A29]"><Pencil size={12} /> Modifica</button>
          )}
          {isDraft ? (
            <button onClick={() => onPublish(post.id)} className="inline-flex items-center gap-1 text-xs font-semibold px-3 py-1.5 rounded-full bg-[#8C6A5D] text-white hover:-translate-y-0.5 transition-transform"><Check size={12} strokeWidth={2} /> Pubblica</button>
          ) : (
            <>
              <InstagramAction post={post} connected={igConnected} onDone={onInstagramDone} />
              <button onClick={() => onUnpublish(post.id)} className="inline-flex items-center gap-1 text-xs font-semibold text-[#5C5A58] hover:text-[#2C2A29]"><EyeOff size={12} /> Rimetti in bozza</button>
            </>
          )}
          <button onClick={remove} className="inline-flex items-center gap-1 text-xs font-semibold text-[#D17A58] hover:underline"><Trash2 size={12} /> Elimina</button>
        </div>
      </div>
    </div>
  );
};

const UploadForm = ({ onDone }) => {
  const [file, setFile] = useState(null);
  const [caption, setCaption] = useState('');
  const [publish, setPublish] = useState(true);
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    if (!file || !caption.trim()) return;
    setBusy(true);
    try {
      await uploadBlogPost(file, caption.trim(), publish);
      toast.success(publish ? 'Foto pubblicata' : 'Bozza creata');
      setFile(null); setCaption(''); e.target.reset(); onDone();
    } catch (error) {
      toast.error(errorMessage(error, 'Caricamento non riuscito'));
    } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="p-5 rounded-lg bg-white border border-[#E5E0D8] mb-8 space-y-3">
      <p className="text-sm font-semibold">Carica una foto</p>
      <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files?.[0] || null)} className="block w-full text-sm" />
      <textarea value={caption} onChange={(e) => setCaption(e.target.value)} rows={2} placeholder="Didascalia"
        className="w-full text-sm border border-[#E5E0D8] rounded-md p-2 focus:outline-none focus:ring-2 focus:ring-[#8C6A5D]/40" />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm text-[#5C5A58]"><input type="checkbox" checked={publish} onChange={(e) => setPublish(e.target.checked)} /> Pubblica subito</label>
        <button type="submit" disabled={busy || !file || !caption.trim()} className="inline-flex items-center gap-2 px-5 py-2 rounded-full bg-[#8C6A5D] text-white text-sm font-semibold disabled:opacity-50">
          {busy ? <Loader2 className="spin" size={16} /> : <Upload size={16} strokeWidth={1.5} />} Carica
        </button>
      </div>
    </form>
  );
};

function Dashboard() {
  const navigate = useNavigate();
  const { logout } = useAuth();
  const [tab, setTab] = useState('drafts');
  const [posts, setPosts] = useState([]);
  const [status, setStatus] = useState({ generating: false, done: 0, total: 0, failed: 0 });
  const [loading, setLoading] = useState(true);
  const [showUpload, setShowUpload] = useState(false);
  const [igConnected, setIgConnected] = useState(false);
  const wasGenerating = useRef(false);

  const load = useCallback(async () => {
    try {
      const [all, st] = await Promise.all([getBlogAllPosts(), getBlogStatus()]);
      setPosts(all.posts || []);
      setStatus(st);
      if (wasGenerating.current && !st.generating) {
        toast.success(`Generazione completata: ${st.done - st.failed} nuove bozze${st.failed ? `, ${st.failed} non riuscite` : ''}`);
      }
      wasGenerating.current = st.generating;
    } catch (error) {
      toast.error(errorMessage(error, 'Impossibile caricare i post'));
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { document.title = 'Admin · Camilla'; load(); }, [load]);
  useEffect(() => { getInstagramStatus().then((s) => setIgConnected(s.connected)).catch(() => {}); }, []);
  useEffect(() => {
    if (!status.generating) return undefined;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [status.generating, load]);

  const act = (fn, ok, fail) => async (...args) => {
    try { await fn(...args); toast.success(ok); load(); } catch (error) { toast.error(errorMessage(error, fail)); }
  };
  const generate = async () => {
    try {
      await triggerBlogGenerate(10);
      toast.success('Generazione di 10 bozze avviata');
      wasGenerating.current = true;
      setStatus((s) => ({ ...s, generating: true, done: 0, total: 10, failed: 0 }));
    } catch (error) { toast.error(errorMessage(error, 'Generazione non avviata')); }
  };

  const drafts = posts.filter((p) => p.status === 'draft');
  const published = posts.filter((p) => p.status === 'published');
  const list = tab === 'drafts' ? drafts : published;

  return (
    <div className="blog-root">
      <div className="max-w-4xl mx-auto px-4 sm:px-10 py-10">
        <div className="flex items-center justify-between mb-8 gap-4">
          <div>
            <Link to="/" className="text-xs tracking-[0.2em] uppercase font-semibold text-[#A8B5A1] hover:text-[#8C6A5D]">← Vai al blog</Link>
            <h1 className="font-blog-serif text-4xl font-light text-[#2C2A29] mt-1">Gestisci il diario</h1>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={() => navigate('/admin/collegamenti')} className="w-11 h-11 rounded-full border border-[#E5E0D8] flex items-center justify-center hover:bg-white" aria-label="Collegamenti"><Link2 size={18} strokeWidth={1.5} /></button>
            <button onClick={() => navigate('/admin/impostazioni')} className="w-11 h-11 rounded-full border border-[#E5E0D8] flex items-center justify-center hover:bg-white" aria-label="Impostazioni"><Settings size={18} strokeWidth={1.5} /></button>
            <button onClick={async () => { await logout(); navigate('/'); }} className="w-11 h-11 rounded-full border border-[#E5E0D8] flex items-center justify-center hover:bg-white" aria-label="Esci"><LogOut size={18} strokeWidth={1.5} /></button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 p-5 rounded-lg bg-[#F4F1EA] border border-[#E5E0D8] mb-4">
          <div>
            <p className="text-sm font-semibold">Generazione automatica quotidiana</p>
            <p className="text-xs text-[#5C5A58] mt-1">
              {status.generating ? `Creazione in corso: ${status.done}/${status.total}` : 'Ogni mattina vengono create nuove bozze da approvare.'}
              {!status.generating && status.last_run_at ? ` Ultima: ${new Date(status.last_run_at).toLocaleString('it-IT')}.` : ''}
            </p>
          </div>
          <div className="flex gap-2">
            <button onClick={() => setShowUpload((v) => !v)} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full border border-[#8C6A5D] text-[#8C6A5D] text-sm font-semibold"><Upload size={16} strokeWidth={1.5} /> Carica</button>
            <button onClick={generate} disabled={status.generating} className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-[#8C6A5D] text-white text-sm font-semibold disabled:opacity-50">
              {status.generating ? <Loader2 className="spin" size={16} /> : <Sparkles size={16} strokeWidth={1.5} />} Genera 10 ora
            </button>
          </div>
        </div>
        {showUpload ? <UploadForm onDone={load} /> : <div className="mb-8" />}

        <div className="flex items-center gap-6 border-b border-[#E5E0D8] mb-6">
          {[['drafts', 'Bozze', drafts.length], ['published', 'Pubblicati', published.length]].map(([key, label, n]) => (
            <button key={key} onClick={() => setTab(key)} className={`pb-3 text-sm font-semibold ${tab === key ? 'text-[#2C2A29] border-b-2 border-[#8C6A5D]' : 'text-[#A8B5A1]'}`}>
              {label} ({loading ? '…' : n})
            </button>
          ))}
        </div>

        {loading ? (
          <div className="flex justify-center py-16"><Loader2 className="spin text-[#8C6A5D]" size={26} /></div>
        ) : list.length ? (
          <div className="space-y-3">
            {list.map((post) => (
              <PostRow key={post.id} post={post} igConnected={igConnected} onInstagramDone={load}
                onPublish={act(publishBlogPost, 'Post pubblicato', 'Pubblicazione non riuscita')}
                onUnpublish={act(unpublishBlogPost, 'Post rimesso in bozza', 'Operazione non riuscita')}
                onDelete={act(deleteBlogPost, 'Post eliminato', 'Eliminazione non riuscita')}
                onSaveCaption={act(updateBlogPost, 'Didascalia aggiornata', 'Aggiornamento non riuscito')} />
            ))}
          </div>
        ) : (
          <p className="text-sm text-[#5C5A58] py-10 text-center">{tab === 'drafts' ? 'Nessuna bozza al momento.' : 'Ancora nessun post pubblicato.'}</p>
        )}
      </div>
    </div>
  );
}

export default function AdminDashboard() {
  return <AdminGuard><Dashboard /></AdminGuard>;
}
