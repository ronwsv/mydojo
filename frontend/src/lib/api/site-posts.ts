import { api, apiFetchBlob } from './client';

// ---------------------------------------------------------------------------
// Tipos — espelham backend/app/schemas/site_posts.py
// ---------------------------------------------------------------------------

export type PostStatus = 'draft' | 'published';

export interface FaqItem {
  q: string;
  a: string;
}

export interface PostListItem {
  id: number;
  slug: string;
  title: string;
  category: string | null;
  status: PostStatus;
  published_at: string | null;
  updated_at: string;
  public_url: string | null;
}

export interface PostRead extends PostListItem {
  excerpt: string | null;
  focus_keyword: string | null;
  cover_image_url: string | null;
  cover_image_alt: string | null;
  body_md: string;
  faq: FaqItem[];
  content_updated_at: string | null;
  created_at: string;
  word_count: number;
  reading_minutes: number;
}

export interface PostWrite {
  title?: string;
  slug?: string | null;
  excerpt?: string | null;
  focus_keyword?: string | null;
  category?: string | null;
  cover_image_url?: string | null;
  cover_image_alt?: string | null;
  body_md?: string;
  faq?: FaqItem[];
}

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

const BASE = '/api/v1/site/posts';

export const listPosts = () => api.get<PostListItem[]>(`${BASE}/`);

export const getPost = (id: number) => api.get<PostRead>(`${BASE}/${id}`);

export const createPost = (body: PostWrite & { title: string }) =>
  api.post<PostRead>(`${BASE}/`, body);

export const updatePost = (id: number, body: PostWrite) =>
  api.patch<PostRead>(`${BASE}/${id}`, body);

export const deletePost = (id: number) => api.del<void>(`${BASE}/${id}`);

export const publishPost = (id: number) => api.post<PostRead>(`${BASE}/${id}/publish`);

export const unpublishPost = (id: number) => api.post<PostRead>(`${BASE}/${id}/unpublish`);

/** HTML do artigo como ficará no site (inclusive rascunho), para <iframe srcdoc>. */
export async function getPostPreviewHtml(id: number): Promise<string> {
  const { blob } = await apiFetchBlob(`${BASE}/${id}/preview`);
  return blob.text();
}
