import React, { useEffect, useState } from 'react';
import { Loader2, MapPin } from 'lucide-react';
import { blogPortraitUrl, getBlogProfile } from '../../api';
import { BlogShell } from '../../components/blog/BlogHeader';
import { SocialLinks } from '../../components/blog/SocialLinks';

export default function BlogAbout() {
  const [profile, setProfile] = useState(null);
  useEffect(() => { getBlogProfile().then(setProfile).catch(() => {}); }, []);

  return (
    <BlogShell>
      {!profile ? (
        <div className="flex justify-center py-24"><Loader2 className="spin text-[#8C6A5D]" size={28} /></div>
      ) : (
        <section className="max-w-5xl mx-auto px-4 sm:px-10 py-16 grid sm:grid-cols-2 gap-12 items-center">
          <div className="rounded-lg overflow-hidden aspect-[4/5] bg-[#F4F1EA]">
            {profile.has_portrait && <img src={blogPortraitUrl} alt={profile.display_name} className="w-full h-full object-cover" />}
          </div>
          <div>
            <p className="text-xs tracking-[0.2em] uppercase font-semibold text-[#A8B5A1] mb-3">Chi sono</p>
            <h1 className="font-blog-serif text-5xl font-light text-[#2C2A29] mb-4">{profile.display_name}</h1>
            <p className="flex items-center gap-1.5 text-sm text-[#5C5A58] mb-6"><MapPin size={14} strokeWidth={1.5} aria-hidden="true" /> {profile.location}</p>
            <p className="text-base leading-relaxed text-[#5C5A58] mb-8">{profile.bio}</p>
            <SocialLinks profile={profile} />
          </div>
        </section>
      )}
    </BlogShell>
  );
}
