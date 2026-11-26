import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Loader2, Lock } from 'lucide-react';
import { blogAdminMe } from '../../api';

// Il login è già garantito da RequireUser; qui verifichiamo che l'utente sia l'admin del blog.
export const AdminGuard = ({ children }) => {
  const [state, setState] = useState('loading');
  useEffect(() => { blogAdminMe().then(() => setState('ok')).catch(() => setState('denied')); }, []);

  if (state === 'loading') {
    return <div className="blog-root flex justify-center items-center"><Loader2 className="spin text-[#8C6A5D]" size={26} /></div>;
  }
  if (state === 'denied') {
    return (
      <div className="blog-root flex flex-col items-center justify-center text-center px-4">
        <div className="w-[76px] h-[76px] rounded-full bg-[#8C6A5D] flex items-center justify-center mb-5"><Lock className="text-white" size={28} strokeWidth={1.5} /></div>
        <h1 className="font-blog-serif text-3xl font-light mb-2">Accesso riservato</h1>
        <p className="text-[#5C5A58] text-sm mb-6">Questo account non è amministratore del blog.</p>
        <Link to="/" className="text-sm text-[#8C6A5D] blog-underline-link">Torna al diario</Link>
      </div>
    );
  }
  return children;
};
