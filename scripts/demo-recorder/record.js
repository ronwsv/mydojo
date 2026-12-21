/**
 * Grava um demo-tour.mp4 (na verdade .webm convertido) do site público de um
 * tenant Bazarof, fazendo scroll suave do topo até o fim.
 *
 * Uso: node record.js <URL> <output-webm>
 * Ex:  node record.js https://bazarof.com.br/idiomasenjoy2learngmailcom out.webm
 */
import { chromium } from 'playwright';
import { mkdir } from 'node:fs/promises';
import { dirname } from 'node:path';

const url = process.argv[2] || 'https://bazarof.com.br/idiomasenjoy2learngmailcom';
const outDir = process.argv[3] || './videos';

const VIEWPORT = { width: 1280, height: 720 };
const SCROLL_DURATION_MS = 16000;    // 16s descendo
const HOLD_TOP_MS = 1500;             // 1.5s parado no topo antes do scroll
const HOLD_BOTTOM_MS = 1500;          // 1.5s parado no fim antes de cortar

(async () => {
  await mkdir(outDir, { recursive: true });

  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: VIEWPORT,
    deviceScaleFactor: 1,
    recordVideo: {
      dir: outDir,
      size: VIEWPORT,
    },
  });

  const page = await context.newPage();
  console.log(`[demo] navegando para ${url}`);
  await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });

  // Aguarda mais um pouco pra fontes/imagens estabilizarem (animações de fade-in etc.)
  await page.waitForTimeout(2000);

  // Total height da página
  const totalHeight = await page.evaluate(() => document.documentElement.scrollHeight);
  const scrollDistance = Math.max(0, totalHeight - VIEWPORT.height);
  console.log(`[demo] altura total: ${totalHeight}px, scroll: ${scrollDistance}px`);

  // Hold inicial no topo
  await page.waitForTimeout(HOLD_TOP_MS);

  // Scroll suave: anima scrollTop ao longo de SCROLL_DURATION_MS
  await page.evaluate(({ distance, duration }) => {
    return new Promise((resolve) => {
      const start = performance.now();
      const tick = (now) => {
        const elapsed = now - start;
        const progress = Math.min(1, elapsed / duration);
        // Easing: easeInOutCubic (suave no início e fim)
        const eased = progress < 0.5
          ? 4 * progress ** 3
          : 1 - Math.pow(-2 * progress + 2, 3) / 2;
        window.scrollTo(0, eased * distance);
        if (progress < 1) requestAnimationFrame(tick);
        else resolve();
      };
      requestAnimationFrame(tick);
    });
  }, { distance: scrollDistance, duration: SCROLL_DURATION_MS });

  // Hold final no rodapé
  await page.waitForTimeout(HOLD_BOTTOM_MS);

  await context.close();
  await browser.close();
  console.log(`[demo] gravação concluída em ${outDir}/`);
})().catch((err) => {
  console.error('[demo] erro:', err);
  process.exit(1);
});
