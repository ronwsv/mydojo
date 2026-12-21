import type { HandleClientError } from '@sveltejs/kit';

// Erro inesperado no navegador (exceção em componente/load). Sem isto o usuário
// via uma tela em branco e nós não recebíamos nada. O código aparece em +error.svelte.
export const handleError: HandleClientError = ({ error, event, status }) => {
  const errorId = Math.random().toString(36).slice(2, 10);
  console.error(`[${errorId}] ${status} em ${event.url.pathname}`, error);
  return { message: 'Algo deu errado nesta tela.', errorId };
};
