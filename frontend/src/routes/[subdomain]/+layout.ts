import { error } from '@sveltejs/kit';
import type { LayoutLoad } from './$types';
import { fetchPublicSite } from '$lib/api/student-portal';
import { getAccessToken } from '$lib/api/client';

export const ssr = false;

export const load: LayoutLoad = async ({ params }) => {
  const { subdomain } = params;
  // Passa o access token se disponível — permite preview de rascunho para OWNER/ADMIN
  const token = getAccessToken();
  try {
    const siteData = await fetchPublicSite(subdomain, token);
    return { subdomain, siteData };
  } catch (e: any) {
    if (e?.status === 404) return { subdomain, siteData: null };
    throw error(503, e?.message ?? 'Escola não encontrada.');
  }
};
