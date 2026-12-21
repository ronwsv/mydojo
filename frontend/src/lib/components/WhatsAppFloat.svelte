<script lang="ts">
  // Botão flutuante de WhatsApp para captação de leads na landing pública.
  // Abre em nova aba com mensagem pré-preenchida via wa.me/.
  //
  // O número e a mensagem são parametrizáveis pra reuso futuro (ex: vitrine
  // por escola), mas por padrão apontam pro contato comercial do Bazarof.

  export let phone = '5511957898152';  // só dígitos com DDI 55, sem espaços/símbolos
  export let message = 'Olá! Quero saber mais sobre o Bazarof.';
  export let label = 'Falar no WhatsApp';

  $: href = `https://wa.me/${phone}?text=${encodeURIComponent(message)}`;
</script>

<a
  {href}
  target="_blank"
  rel="noopener noreferrer"
  aria-label={label}
  class="whatsapp-float"
>
  <svg viewBox="0 0 32 32" fill="currentColor" aria-hidden="true">
    <path d="M16.001 3C9.374 3 3.999 8.374 3.999 15c0 2.42.715 4.668 1.94 6.563L4 29l7.66-1.927A12.943 12.943 0 0 0 16 27c6.627 0 12-5.373 12-12s-5.372-12-11.999-12zm0 21.6c-1.92 0-3.71-.518-5.252-1.418l-.376-.222-4.547 1.144 1.214-4.43-.245-.395A9.585 9.585 0 0 1 6.4 15c0-5.293 4.308-9.6 9.6-9.6 5.292 0 9.6 4.307 9.6 9.6s-4.308 9.6-9.6 9.6zm5.466-7.187c-.299-.15-1.77-.873-2.044-.972-.274-.1-.473-.15-.673.15-.198.298-.772.971-.946 1.171-.174.2-.348.224-.647.075-.298-.15-1.262-.465-2.405-1.483-.889-.793-1.488-1.772-1.662-2.07-.174-.298-.019-.46.13-.609.134-.133.298-.347.448-.521.149-.174.198-.298.298-.498.099-.199.05-.373-.024-.522-.075-.149-.673-1.62-.922-2.22-.243-.583-.49-.503-.673-.512-.174-.008-.373-.01-.572-.01-.198 0-.522.074-.795.372-.273.298-1.043 1.02-1.043 2.487s1.067 2.886 1.216 3.085c.149.199 2.099 3.207 5.087 4.497.711.307 1.266.49 1.698.628.713.227 1.362.195 1.876.118.572-.085 1.77-.722 2.018-1.42.249-.697.249-1.295.174-1.42-.074-.124-.273-.198-.572-.347z"/>
  </svg>
  <span class="text">Quer saber mais? Chame no WhatsApp</span>
</a>

<style>
  .whatsapp-float {
    position: fixed;
    bottom: 1.5rem;
    right: 1.5rem;
    z-index: 50;
    display: inline-flex;
    align-items: center;
    gap: 0.625rem;
    padding: 0.875rem 1rem;
    border-radius: 9999px;
    background-color: #25d366;          /* verde oficial do WhatsApp */
    color: #ffffff;
    box-shadow: 0 6px 20px rgba(37, 211, 102, 0.35), 0 2px 8px rgba(0, 0, 0, 0.18);
    transition: transform .15s ease, box-shadow .2s ease, background-color .2s ease;
    text-decoration: none;
  }

  .whatsapp-float:hover {
    transform: translateY(-2px);
    background-color: #1ebd5b;
    box-shadow: 0 10px 28px rgba(37, 211, 102, 0.45), 0 4px 12px rgba(0, 0, 0, 0.22);
  }

  .whatsapp-float:focus-visible {
    outline: 3px solid rgba(255, 255, 255, 0.7);
    outline-offset: 2px;
  }

  .whatsapp-float svg {
    width: 1.5rem;
    height: 1.5rem;
    flex-shrink: 0;
  }

  .text {
    font-size: 0.875rem;
    font-weight: 600;
    line-height: 1;
    white-space: nowrap;
  }

  /* Em mobile, mostra só o ícone redondo pra não atrapalhar */
  @media (max-width: 640px) {
    .whatsapp-float {
      padding: 0.875rem;
    }
    .text {
      display: none;
    }
  }
</style>
