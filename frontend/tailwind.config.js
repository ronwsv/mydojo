/** @type {import('tailwindcss').Config} */
export default {
  content: ['./src/**/*.{html,js,svelte,ts}'],
  theme: {
    extend: {
      colors: {
        // Azul-petróleo profissional — confiança, saber
        brand: {
          50:  '#eff5fb',
          100: '#d9e8f4',
          200: '#b3d1e9',
          300: '#7fb0d8',
          400: '#4d8ec5',
          500: '#2b6db0',
          600: '#215594',
          700: '#1e4a80',
          800: '#1e3a5f', // ← azul principal
          900: '#142840',
        },
        // Laranja-acento — acolhimento, ação
        accent: {
          50:  '#fff4ec',
          100: '#ffe3cf',
          200: '#ffc49d',
          300: '#ffa06b',
          400: '#f8843e',
          500: '#f07b30', // ← laranja principal
          600: '#d9631e',
          700: '#b55018',
          800: '#8f3f14',
          900: '#733213',
        },
      },
      fontFamily: {
        // Corpo e interface. Inter Tight tem largura menor que a Inter —
        // segura melhor linhas em português, que são ~20% mais longas.
        sans: ['Inter Tight', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        // Display. Ver `.font-display` em app.css: fixa opsz 144.
        display: ['Fraunces', 'Georgia', 'ui-serif', 'serif'],
      },
    },
  },
  plugins: [],
};
