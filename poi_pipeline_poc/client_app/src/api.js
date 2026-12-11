import axios from 'axios';

export const API_ORIGIN = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

const api = axios.create({ baseURL: `${API_ORIGIN}/api`, timeout: 20000 });

export const fetchPoisInBounds = (b) => api.get('/pois', { params: b }).then((r) => r.data.data);
export const upsertPoi = (poi) => api.post('/pois', poi).then((r) => r.data);
export const fetchPoiDetail = (poiId) => api.get(`/pois/${encodeURIComponent(poiId)}`).then((r) => r.data);
export const startCollect = (poiId) => api.post(`/pois/${encodeURIComponent(poiId)}/collect`).then((r) => r.data);
export const fetchTask = (taskId) => api.get(`/tasks/${taskId}`).then((r) => r.data);
export const fetchHealth = () => api.get('/health', { timeout: 5000 }).then((r) => r.data);

export const uploadMenuPhoto = (poi, file) => {
  const form = new FormData();
  form.append('file', file);
  return api
    .post('/extract', form, {
      params: { poi_id: poi.poi_id, shop_name: poi.name, category: poi.category || '' },
      timeout: 60000,
    })
    .then((r) => r.data);
};

/** 사용자 제보 썸네일은 '/uploads/...' 상대경로 → API 서버 주소를 붙인다 */
export const resolveImageUrl = (url) => (url && url.startsWith('/') ? `${API_ORIGIN}${url}` : url);

export const errorMessage = (err) =>
  err?.response?.data?.detail || err?.response?.data?.error || err?.message || '알 수 없는 오류';
