import React from 'react';
import { Link } from 'react-router-dom';
import { Sprout } from 'lucide-react';

export const BlogHeader = () => (
  <header className="sticky top-0 z-30 backdrop-blur-xl bg-[#FDFBF7]/80 border-b border-[#E5E0D8]">
    <div className="max-w-5xl mx-auto px-4 sm:px-10 py-4 flex items-center justify-between">
      <Link to="/" className="flex items-center gap-2 group" data-testid="blog-home-link">
        <Sprout size={20} strokeWidth={1.5} className="text-[#8C6A5D] group-hover:rotate-12 transition-transform duration-500" aria-hidden="true" />
        <span className="font-blog-serif text-2xl tracking-tight text-[#2C2A29]">Camilla <span className="text-[#A8B5A1]">in Roma</span></span>
      </Link>
      <nav className="flex items-center gap-6 text-sm font-medium">
        <Link to="/about" className="blog-underline-link text-[#5C5A58] hover:text-[#2C2A29] transition-colors">About</Link>
      </nav>
    </div>
  </header>
);

export const BlogFooter = () => (
  <footer className="border-t border-[#E5E0D8] py-10 text-center text-xs text-[#5C5A58]">
    © {new Date().getFullYear()} Camilla · Vita quotidiana da Roma
  </footer>
);

export const BlogShell = ({ children }) => (
  <div className="blog-root">
    <div className="blog-grain" />
    <div className="relative z-10">
      <BlogHeader />
      {children}
      <BlogFooter />
    </div>
  </div>
);
