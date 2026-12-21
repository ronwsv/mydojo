/**
 * Gera `static/og-image.png` (1200×630) a partir de um template SVG.
 *
 * Mensagem: transformação — "Você ensina. O Bazarof organiza." com headline
 * forte à esquerda e badges dos módulos/portais à direita.
 *
 * IMPORTANTE: as fontes são EMBARCADAS via @font-face base64 (DejaVu Sans,
 * em scripts/assets/). Isso evita o bug histórico em que o texto virava
 * quadrados (□□□) quando o ambiente que rasteriza o SVG (sharp/librsvg ou
 * resvg) não tinha a fonte instalada — caso típico do container node:alpine.
 * Não depende de nenhuma fonte do sistema.
 *
 * Uso:
 *   node scripts/generate-og-image.mjs
 *
 * Idempotente. Requer `sharp` (já é dependência de prod). Em dev sem sharp:
 * `npm install --no-save sharp`.
 */

import { readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = resolve(__dirname, '..');
const logoPath = resolve(root, 'static/logo.svg');
const outputPath = resolve(root, 'static/og-image.png');

const logoB64 = Buffer.from(readFileSync(logoPath, 'utf-8')).toString('base64');

// Fontes embarcadas — garante render consistente em qualquer ambiente.
const fontBoldB64 = readFileSync(resolve(__dirname, 'assets/Font-Bold.ttf')).toString('base64');
const fontRegB64 = readFileSync(resolve(__dirname, 'assets/Font-Regular.ttf')).toString('base64');

const WIDTH = 1200;
const HEIGHT = 630;
const BG = '#0b1829';
const PANEL = '#0f1e33';
const ACCENT = '#f07b30';
const TEXT = '#ffffff';
const MUTED = 'rgba(255,255,255,0.55)';
const CARD = 'rgba(255,255,255,0.05)';
const CARD_BORDER = 'rgba(255,255,255,0.10)';

// Badges dos módulos/portais — o que o Bazarof entrega.
const badges = [
  'Captação',
  'CRM',
  'Contratos',
  'Cobrança',
  'Agenda',
  'Portal do Aluno',
  'Portal do Contador · DRE',
  'Dashboard · MRR',
];

// Monta as "pílulas" de badge em coluna no lado direito.
const badgeX = 720;
const badgeStartY = 150;
const badgeGap = 55;
const badgesSvg = badges
  .map((label, i) => {
    const y = badgeStartY + i * badgeGap;
    const w = 60 + label.length * 13;
    return `
    <g transform="translate(${badgeX}, ${y})">
      <rect x="0" y="0" width="${w}" height="42" rx="21" fill="${CARD}" stroke="${CARD_BORDER}" />
      <circle cx="26" cy="21" r="5" fill="${ACCENT}" />
      <text x="46" y="28" font-family="Brand" font-size="22" font-weight="400" fill="${TEXT}">${label}</text>
    </g>`;
  })
  .join('');

const ogSvg = `
<svg width="${WIDTH}" height="${HEIGHT}" viewBox="0 0 ${WIDTH} ${HEIGHT}" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">
  <defs>
    <style>
      @font-face { font-family: 'Brand'; font-weight: 400; src: url(data:font/ttf;base64,${fontRegB64}) format('truetype'); }
      @font-face { font-family: 'Brand'; font-weight: 800; src: url(data:font/ttf;base64,${fontBoldB64}) format('truetype'); }
    </style>
    <radialGradient id="glow" cx="22%" cy="18%" r="70%">
      <stop offset="0%" stop-color="${ACCENT}" stop-opacity="0.22" />
      <stop offset="100%" stop-color="${BG}" stop-opacity="0" />
    </radialGradient>
  </defs>

  <!-- Fundo -->
  <rect width="100%" height="100%" fill="${BG}" />
  <rect width="100%" height="100%" fill="url(#glow)" />
  <!-- Painel lateral direito sutil -->
  <rect x="680" y="0" width="520" height="${HEIGHT}" fill="${PANEL}" opacity="0.45" />

  <!-- Marca: logo + nome -->
  <g transform="translate(80, 70)">
    <rect x="0" y="0" width="64" height="64" rx="15" fill="${ACCENT}" />
    <image x="8" y="8" width="48" height="48" xlink:href="data:image/svg+xml;base64,${logoB64}" />
    <text x="82" y="44" font-family="Brand" font-size="44" font-weight="800" fill="${TEXT}">Bazar<tspan fill="${ACCENT}">of</tspan></text>
  </g>

  <!-- Headline de transformação -->
  <text x="80" y="280" font-family="Brand" font-size="58" font-weight="800" fill="${TEXT}">Você ensina.</text>
  <text x="80" y="350" font-family="Brand" font-size="58" font-weight="800" fill="${ACCENT}">O Bazarof organiza.</text>

  <!-- Subheadline -->
  <text x="80" y="418" font-family="Brand" font-size="26" font-weight="400" fill="${MUTED}">Da captação ao DRE — tudo que acontece</text>
  <text x="80" y="454" font-family="Brand" font-size="26" font-weight="400" fill="${MUTED}">fora da sala, em uma só plataforma.</text>

  <!-- Selo de trial -->
  <g transform="translate(80, 500)">
    <rect x="0" y="0" width="340" height="48" rx="24" fill="${ACCENT}" />
    <text x="170" y="32" text-anchor="middle" font-family="Brand" font-size="24" font-weight="800" fill="${TEXT}">7 dias grátis · sem cartão</text>
  </g>

  <!-- Badges dos módulos (lado direito) -->
  ${badgesSvg}

  <!-- URL no rodapé -->
  <text x="80" y="595" font-family="Brand" font-size="22" font-weight="800" fill="${ACCENT}" letter-spacing="2">bazarof.com.br</text>
</svg>
`;

await sharp(Buffer.from(ogSvg)).png({ compressionLevel: 9, quality: 92 }).toFile(outputPath);

console.log(`OG image gerada: ${outputPath} (${WIDTH}×${HEIGHT})`);
