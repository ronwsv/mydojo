/**
 * Blog da plataforma (bazarof.com.br/blog) — cliente do painel super-admin.
 * Espelha backend/app/api/v1/endpoints/platform_blog.py (admin_router).
 */
import { adminApi, adminFetch, getAdminAccessToken } from './admin-client';
import { API_BASE_URL, ApiError } from './client';
import type { PostListItem, PostRead, PostWrite } from './site-posts';

export type { FaqItem, PostStatus } from './site-posts';

export interface PlatformPostListItem extends PostListItem {
  author_name: string;
}

export interface PlatformPostRead extends PostRead {
  author_name: string;
}

export interface PlatformPostWrite extends PostWrite {
  author_name?: string | null;
}

/** Autores sugeridos no editor (autoria humana pesa para Google e IAs). */
export const BLOG_AUTHORS = ['Dennis George Viera', 'Ron Williams Viera', 'Equipe Bazarof'];

const BASE = '/api/v1/admin/blog';

export const listPlatformPosts = () => adminApi.get<PlatformPostListItem[]>(`${BASE}/`);

export const getPlatformPost = (id: number) => adminApi.get<PlatformPostRead>(`${BASE}/${id}`);

export const createPlatformPost = (body: PlatformPostWrite & { title: string }) =>
  adminApi.post<PlatformPostRead>(`${BASE}/`, body);

export const updatePlatformPost = (id: number, body: PlatformPostWrite) =>
  adminApi.patch<PlatformPostRead>(`${BASE}/${id}`, body);

export const deletePlatformPost = (id: number) => adminApi.delete<void>(`${BASE}/${id}`);

export const publishPlatformPost = (id: number) => adminApi.post<PlatformPostRead>(`${BASE}/${id}/publish`);

export const unpublishPlatformPost = (id: number) => adminApi.post<PlatformPostRead>(`${BASE}/${id}/unpublish`);

/** Corpo renderizado (mesmo HTML sanitizado da página pública), inclusive de rascunho. */
export const previewPlatformPost = (id: number) =>
  adminApi.get<{ html: string }>(`${BASE}/${id}/preview`);

/**
 * Upload de imagem (capa ou corpo). multipart: não passa pelo adminFetch, que
 * fixa Content-Type JSON. Se o access token expirou, uma chamada qualquer via
 * adminFetch faz o refresh e tentamos de novo uma vez.
 */
export async function uploadBlogImage(file: File, _retry = true): Promise<{ url: string }> {
  const form = new FormData();
  form.append('file', file);
  const token = getAdminAccessToken();
  const response = await fetch(`${API_BASE_URL}${BASE}/upload-image`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: form,
  });
  if (response.status === 401 && _retry) {
    await adminFetch(`${BASE}/`, { method: 'GET' });
    return uploadBlogImage(file, false);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const msg = typeof body.detail === 'string' ? body.detail : 'Erro ao enviar a imagem.';
    throw new ApiError(response.status, msg);
  }
  return response.json();
}
