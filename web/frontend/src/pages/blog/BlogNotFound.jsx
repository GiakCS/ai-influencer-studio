import React from 'react';
import { Link } from 'react-router-dom';

export default function BlogNotFound() {
  return (
    <div className="blog-root flex flex-col items-center justify-center text-center px-4">
      <p className="font-blog-serif text-5xl font-light text-[#2C2A29] mb-3">Pagina non trovata</p>
      <p className="text-[#5C5A58] text-sm mb-6">Questo indirizzo non esiste.</p>
      <Link to="/" className="text-sm text-[#8C6A5D] blog-underline-link">Torna al diario</Link>
    </div>
  );
}
