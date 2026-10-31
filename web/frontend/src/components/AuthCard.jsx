import React from 'react';
import { Sparkles } from 'lucide-react';

export default function AuthCard({ title, subtitle, children, footer }) {
  return (
    <div className="min-h-screen flex items-center justify-center px-5 py-10">
      <div className="w-full max-w-[420px] fade-in">
        <div className="flex flex-col items-center text-center mb-7">
          <div className="gradient-brand w-16 h-16 rounded-3xl flex items-center justify-center shadow-lg shadow-fuchsia-900/40 mb-4">
            <Sparkles className="text-white" size={28} aria-hidden="true" />
          </div>
          <p className="text-[12px] font-bold tracking-[0.25em] gradient-text mb-2">AI INFLUENCER STUDIO</p>
          <h1 className="text-3xl font-extrabold mb-1">{title}</h1>
          {subtitle && <p className="text-[var(--muted)] text-sm">{subtitle}</p>}
        </div>
        <div className="card-surface rounded-3xl p-6">{children}</div>
        {footer && <p className="text-center text-sm text-[var(--muted)] mt-5">{footer}</p>}
      </div>
    </div>
  );
}
