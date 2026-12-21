// Tipos globais do SvelteKit.
declare global {
  namespace App {
    // `errorId` é gerado pelos hooks de erro (hooks.client.ts / hooks.server.ts) e
    // mostrado em +error.svelte para o usuário informar no suporte.
    interface Error {
      message: string;
      errorId?: string;
    }
  }
}

export {};
