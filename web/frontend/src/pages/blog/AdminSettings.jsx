import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { ChevronLeft, Loader2, Save } from 'lucide-react';
import { errorMessage, getBlogSettings, updateBlogSettings } from '../../api';
import { AdminGuard } from '../../components/blog/AdminGuard';

const inputClass = 'w-full px-4 py-3 rounded-lg border border-[#E5E0D8] bg-white text-sm text-[#2C2A29] focus:outline-none focus:ring-2 focus:ring-[#8C6A5D]/40';
const FIELDS = [
  ['display_name', 'Nome visualizzato'],
  ['tagline', 'Frase introduttiva'],
  ['bio', 'Biografia', true],
  ['location', 'Città'],
  ['instagram_url', 'Link Instagram / Threads'],
  ['fanvue_url', 'Link Fanvue'],
  ['character_id', 'ID personaggio dello Studio (per generare le foto)'],
];

function SettingsForm() {
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => { getBlogSettings().then(setForm).catch(() => toast.error('Impostazioni non disponibili')); }, []);

  const save = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = Object.fromEntries(FIELDS.map(([k]) => [k, form[k] || '']));
      setForm(await updateBlogSettings(payload));
      toast.success('Impostazioni salvate');
    } catch (error) {
      toast.error(errorMessage(error, 'Salvataggio non riuscito'));
    } finally { setSaving(false); }
  };

  if (!form) return <div className="blog-root flex justify-center py-24"><Loader2 className="spin text-[#8C6A5D]" size={26} /></div>;

  return (
    <div className="blog-root">
      <div className="max-w-xl mx-auto px-4 sm:px-10 py-10">
        <Link to="/admin" className="inline-flex items-center gap-1.5 text-sm text-[#5C5A58] hover:text-[#2C2A29] mb-6"><ChevronLeft size={16} /> Pannello Admin</Link>
        <h1 className="font-blog-serif text-4xl font-light text-[#2C2A29] mb-8">Profilo e link</h1>
        <form onSubmit={save}>
          {FIELDS.map(([key, label, multiline]) => (
            <div className="mb-5" key={key}>
              <label htmlFor={key} className="block text-xs tracking-[0.15em] uppercase font-semibold text-[#A8B5A1] mb-2">{label}</label>
              {multiline
                ? <textarea id={key} rows={5} className={inputClass} value={form[key] || ''} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
                : <input id={key} className={inputClass} value={form[key] || ''} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />}
            </div>
          ))}
          <button type="submit" disabled={saving} className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-[#8C6A5D] text-white text-sm font-semibold disabled:opacity-50">
            {saving ? <Loader2 className="spin" size={16} /> : <Save size={16} strokeWidth={1.5} />} Salva modifiche
          </button>
        </form>
      </div>
    </div>
  );
}

export default function AdminSettings() {
  return <AdminGuard><SettingsForm /></AdminGuard>;
}
