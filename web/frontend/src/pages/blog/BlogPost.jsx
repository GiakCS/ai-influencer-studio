import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ChevronLeft, Loader2 } from 'lucide-react';
import { blogMediaUrl, getBlogPost } from '../../api';
import { BlogShell } from '../../components/blog/BlogHeader';

export default function BlogPost() {
  const { id } = useParams();
  const [post, setPost] = useState(null);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    setPost(null); setNotFound(false);
    getBlogPost(id).then(setPost).catch(() => setNotFound(true));
  }, [id]);

  const date = post?.published_at
    ? new Date(post.published_at).toLocaleDateString('it-IT', { day: 'numeric', month: 'long', year: 'numeric' })
    : '';

  return (
    <BlogShell>
      {notFound ? (
        <div className="max-w-xl mx-auto px-4 py-24 text-center">
          <p className="font-blog-serif text-2xl text-[#2C2A29] mb-4">Questo momento non è più qui.</p>
          <Link to="/" className="text-sm text-[#8C6A5D] blog-underline-link">Torna al diario</Link>
        </div>
      ) : !post ? (
        <div className="flex justify-center py-24"><Loader2 className="spin text-[#8C6A5D]" size={28} /></div>
      ) : (
        <article className="blog-fade-up pb-20">
          <div className="max-w-4xl mx-auto px-4 sm:px-10 pt-6">
            <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-[#5C5A58] hover:text-[#2C2A29] mb-6">
              <ChevronLeft size={16} aria-hidden="true" /> Diario
            </Link>
          </div>
          <div className="max-w-3xl mx-auto px-4 sm:px-10">
            <img src={blogMediaUrl(post.image_id)} alt={post.caption} className="w-full rounded-lg object-cover max-h-[80vh]" />
          </div>
          <div className="max-w-lg mx-auto px-4 sm:px-10 mt-8 text-center">
            <p className="text-xs tracking-[0.2em] uppercase text-[#A8B5A1] mb-3">{date}</p>
            <p className="font-blog-serif text-2xl leading-relaxed text-[#2C2A29]">{post.caption}</p>
          </div>
        </article>
      )}
    </BlogShell>
  );
}
