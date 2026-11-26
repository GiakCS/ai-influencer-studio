import React from 'react';
import { Link } from 'react-router-dom';
import { blogMediaUrl } from '../../api';

// Alterna card alte e basse per un effetto "masonry"
const TALL = [true, false, false, true, false, false, true, false];

export const BlogPostCard = ({ post, index }) => {
  const tall = TALL[index % TALL.length];
  return (
    <Link
      to={`/post/${post.id}`}
      style={{ animationDelay: `${(index % 6) * 70}ms` }}
      className={`blog-fade-up relative overflow-hidden rounded-lg group bg-[#F4F1EA] h-full w-full ${tall ? 'row-span-2' : 'row-span-1'}`}
    >
      <img src={blogMediaUrl(post.image_id)} alt={post.caption || 'Momento di vita quotidiana'} loading="lazy"
        className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105" />
      <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-black/0 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300 flex items-end p-4">
        <p className="text-white text-sm leading-snug line-clamp-3">{post.caption}</p>
      </div>
    </Link>
  );
};
