import React from 'react';
import { Heart, Instagram } from 'lucide-react';

export const SocialLinks = ({ profile }) => (
  <div className="flex flex-wrap items-center gap-4">
    {profile?.instagram_url && (
      <a href={profile.instagram_url} target="_blank" rel="noreferrer"
        className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-[#8C6A5D] text-white text-sm font-semibold hover:-translate-y-0.5 hover:shadow-lg hover:shadow-[#8C6A5D]/30 transition-all duration-300">
        <Instagram size={16} strokeWidth={1.5} aria-hidden="true" /> Instagram
      </a>
    )}
    {profile?.fanvue_url && (
      <a href={profile.fanvue_url} target="_blank" rel="noreferrer"
        className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full border border-[#D17A58] text-[#D17A58] text-sm font-semibold hover:-translate-y-0.5 hover:bg-[#D17A58] hover:text-white transition-all duration-300">
        <Heart size={16} strokeWidth={1.5} aria-hidden="true" /> Fanvue
      </a>
    )}
  </div>
);
