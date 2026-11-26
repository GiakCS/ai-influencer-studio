import React, { useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { getBlogPosts, getBlogProfile } from '../../api';
import { BlogShell } from '../../components/blog/BlogHeader';
import { BlogPostCard } from '../../components/blog/BlogPostCard';
import { SocialLinks } from '../../components/blog/SocialLinks';

export default function BlogHome() {
  const [profile, setProfile] = useState(null);
  const [posts, setPosts] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    document.title = 'Camilla · Vita a Roma';
    Promise.all([getBlogProfile(), getBlogPosts(60)])
      .then(([p, d]) => { setProfile(p); setPosts(d.posts || []); })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  return (
    <BlogShell>
      <section className="max-w-5xl mx-auto px-4 sm:px-10 pt-16 pb-14">
        <p className="blog-fade-up text-xs tracking-[0.2em] uppercase font-semibold text-[#A8B5A1] mb-4">Diario di tutti i giorni · Roma</p>
        <h1 className="blog-fade-up font-blog-serif text-5xl sm:text-6xl tracking-tight leading-none font-light text-[#2C2A29] max-w-2xl">
          {profile?.tagline || 'Un piccolo giardino e un armadio vintage, un giorno alla volta.'}
        </h1>
        <p className="blog-fade-up text-base leading-relaxed text-[#5C5A58] max-w-xl mt-6">{profile?.bio}</p>
        <div className="mt-8"><SocialLinks profile={profile} /></div>
      </section>

      <section className="max-w-5xl mx-auto px-4 sm:px-10 pb-24">
        {loading ? (
          <div className="flex justify-center py-24"><Loader2 className="spin text-[#8C6A5D]" size={28} /></div>
        ) : posts.length ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 auto-rows-[160px] sm:auto-rows-[220px] gap-3 sm:gap-6">
            {posts.map((post, i) => <BlogPostCard key={post.id} post={post} index={i} />)}
          </div>
        ) : (
          <p className="text-center text-[#5C5A58] py-20 font-blog-serif text-xl">I primi momenti stanno per arrivare. Torna presto.</p>
        )}
      </section>
    </BlogShell>
  );
}
