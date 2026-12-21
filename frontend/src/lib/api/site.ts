import { api, apiFetch } from './client';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export type CtaType = 'whatsapp' | 'email' | 'form';

export interface SiteContentRead {
  id: number;
  tenant_id: number;
  display_name: string | null;
  title: string | null;
  bio: string | null;
  photo_url: string | null;
  video_url: string | null;
  gallery_image_1: string | null;
  gallery_image_2: string | null;
  gallery_image_3: string | null;
  whatsapp: string | null;
  contact_email: string | null;
  instagram_url: string | null;
  linkedin_url: string | null;
  facebook_url: string | null;
  primary_cta: CtaType;
  primary_color: string;
  is_published: boolean;
  meta_title: string | null;
  meta_description: string | null;
  google_place_id: string | null;
  google_maps_embed_url: string | null;
  updated_at: string;
}

export interface SiteContentUpdate {
  display_name?: string;
  title?: string;
  bio?: string;
  photo_url?: string;
  video_url?: string;
  gallery_image_1?: string | null;
  gallery_image_2?: string | null;
  gallery_image_3?: string | null;
  whatsapp?: string;
  contact_email?: string;
  instagram_url?: string;
  linkedin_url?: string;
  facebook_url?: string;
  primary_cta?: CtaType;
  primary_color?: string;
  meta_title?: string;
  meta_description?: string;
  google_place_id?: string | null;
  google_maps_embed_url?: string | null;
}

export interface GoogleReview {
  author_name: string;
  rating: number;
  text: string;
  relative_time: string;
  profile_photo_url: string | null;
}

export interface ServiceRead {
  id: number;
  tenant_id: number;
  title: string;
  description: string | null;
  price_display: string | null;
  order_index: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ServiceCreate {
  title: string;
  description?: string;
  price_display?: string;
  order_index?: number;
}

export interface ServiceUpdate {
  title?: string;
  description?: string;
  price_display?: string;
  order_index?: number;
  is_active?: boolean;
}

export interface TestimonialRead {
  id: number;
  tenant_id: number;
  student_name: string;
  text: string;
  level_before: string | null;
  level_after: string | null;
  photo_url: string | null;
  order_index: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TestimonialCreate {
  student_name: string;
  text: string;
  level_before?: string;
  level_after?: string;
  photo_url?: string;
  order_index?: number;
}

export interface TestimonialUpdate {
  student_name?: string;
  text?: string;
  level_before?: string;
  level_after?: string;
  photo_url?: string;
  order_index?: number;
  is_active?: boolean;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export const getSiteContent = () =>
  api.get<SiteContentRead>('/api/v1/site/');

export const updateSiteContent = (body: SiteContentUpdate) =>
  api.put<SiteContentRead>('/api/v1/site/', body);

/** Alterna publicado ↔ rascunho (OWNER only). */
export const togglePublish = () =>
  api.post<SiteContentRead>('/api/v1/site/publish');

export const listServices = () =>
  api.get<ServiceRead[]>('/api/v1/site/services/');

export const createService = (body: ServiceCreate) =>
  api.post<ServiceRead>('/api/v1/site/services/', body);

export const updateService = (id: number, body: ServiceUpdate) =>
  api.patch<ServiceRead>(`/api/v1/site/services/${id}`, body);

export const deleteService = (id: number) =>
  api.del<void>(`/api/v1/site/services/${id}`);

export const listTestimonials = () =>
  api.get<TestimonialRead[]>('/api/v1/site/testimonials/');

export const createTestimonial = (body: TestimonialCreate) =>
  api.post<TestimonialRead>('/api/v1/site/testimonials/', body);

export const updateTestimonial = (id: number, body: TestimonialUpdate) =>
  api.patch<TestimonialRead>(`/api/v1/site/testimonials/${id}`, body);

export const deleteTestimonial = (id: number) =>
  api.del<void>(`/api/v1/site/testimonials/${id}`);

export const getGoogleReviews = () =>
  api.get<GoogleReview[]>('/api/v1/site/google-reviews');

// ---------------------------------------------------------------------------
// Mensagens de contato (inbox autenticado)
// ---------------------------------------------------------------------------

export interface ContactMessageRead {
  id: number;
  tenant_id: number;
  name: string;
  email: string;
  phone: string | null;
  message: string;
  is_read: boolean;
  created_at: string;
}

export const listContactMessages = () =>
  api.get<ContactMessageRead[]>('/api/v1/site/contact-messages');

export const markContactRead = (id: number) =>
  api.patch<ContactMessageRead>(`/api/v1/site/contact-messages/${id}/read`);

export const deleteContactMessage = (id: number) =>
  api.del<void>(`/api/v1/site/contact-messages/${id}`);

// ---------------------------------------------------------------------------
// Upload de imagem (multipart/form-data — não usa api.post para não forçar JSON)
// ---------------------------------------------------------------------------

// Via apiFetch (FormData sem Content-Type forçado) para renovar o token vencido.
export function uploadImage(file: File): Promise<{ url: string }> {
  const form = new FormData();
  form.append('file', file);
  return apiFetch<{ url: string }>('/api/v1/site/upload-image', { method: 'POST', body: form });
}
