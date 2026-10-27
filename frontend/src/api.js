import axios from 'axios';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

const client = axios.create({ baseURL: API });

export const listCharacters = () => client.get('/characters').then((r) => r.data);
export const createCharacter = (payload) => client.post('/characters', payload).then((r) => r.data);
export const getCharacter = (id) => client.get(`/characters/${id}`).then((r) => r.data);
export const deleteCharacter = (id) => client.delete(`/characters/${id}`).then((r) => r.data);
export const generatePhotos = (id, count, theme) => client.post(`/characters/${id}/generate-photos`, { count, theme }).then((r) => r.data);
export const generateVideo = (id, photoId, duration) => client.post(`/characters/${id}/generate-video`, { photo_id: photoId, duration }).then((r) => r.data);

export const coverUrl = (id) => `${API}/characters/${id}/cover`;
export const photoUrl = (id) => `${API}/photos/${id}`;
export const videoUrl = (id) => `${API}/videos/${id}`;
export const mediaUrl = (item) => item.kind === 'video' ? videoUrl(item.id) : photoUrl(item.id);
