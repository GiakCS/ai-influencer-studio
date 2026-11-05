import axios from 'axios';

// Same origin in both dev (Vite proxy) and production (served by FastAPI)
const client = axios.create({ baseURL: '/api', withCredentials: true });

let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

client.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error?.config?.url || '';
    if (error?.response?.status === 401 && !url.startsWith('/auth/')) onUnauthorized();
    return Promise.reject(error);
  },
);

export const errorMessage = (error, fallback) => {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg.replace(/^Value error, /, '');
  return fallback;
};

const data = (r) => r.data;

export const me = () => client.get('/auth/me').then(data);
export const login = (email, password) => client.post('/auth/login', { email, password }).then(data);
export const register = (email, password, acceptTerms) => client.post('/auth/register', { email, password, accept_terms: acceptTerms }).then(data);
export const logout = () => client.post('/auth/logout').then(data);
export const logoutAll = () => client.post('/auth/logout-all').then(data);

export const billingStatus = () => client.get('/billing/status').then(data);
export const startCheckout = () => client.post('/billing/checkout').then(data);
export const syncCheckout = (sessionId) => client.post('/billing/sync', { session_id: sessionId }).then(data);
export const openPortal = () => client.post('/billing/portal').then(data);

export const listCharacters = () => client.get('/characters').then(data);
export const createCharacter = (payload) => client.post('/characters', payload).then(data);
export const getCharacter = (id) => client.get(`/characters/${id}`).then(data);
export const deleteCharacter = (id) => client.delete(`/characters/${id}`).then(data);
export const generatePhotos = (id, count, theme, style) => client.post(`/characters/${id}/generate-photos`, { count, theme, style }).then(data);
export const generateVideo = (id, photoId, duration, style) => client.post(`/characters/${id}/generate-video`, { photo_id: photoId, duration, style }).then(data);

export const coverUrl = (id, version = '') => `/api/characters/${id}/cover${version ? `?v=${version}` : ''}`;
export const photoUrl = (id) => `/api/photos/${id}`;
export const videoUrl = (id) => `/api/videos/${id}`;
export const mediaUrl = (item) => (item.kind === 'video' ? videoUrl(item.id) : photoUrl(item.id));
