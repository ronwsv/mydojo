#!/usr/bin/env python3
"""
Grava um screencast do site vitrine demo (scroll suave do topo ao rodapé).

Saída: out/video.webm  → depois convertido pra MP4 por record_demo.sh

Uso:
    venv/bin/python record_demo.py
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "https://bazarof.com.br/demo"
VIEWPORT = {"width": 1280, "height": 800}
OUT_DIR = Path(__file__).parent / "out"


def main() -> int:
    OUT_DIR.mkdir(exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport=VIEWPORT,
            record_video_dir=str(OUT_DIR),
            record_video_size=VIEWPORT,
            device_scale_factor=1,
        )
        page = context.new_page()

        print(f"→ Abrindo {URL}")
        page.goto(URL, wait_until="networkidle", timeout=60_000)
        page.wait_for_timeout(1500)  # respira no topo antes de descer

        # Altura total da página
        total = page.evaluate("document.body.scrollHeight")
        print(f"→ Altura da página: {total}px")

        # Scroll suave: passos pequenos com pausa curta → vídeo fluido.
        # ~22 px por passo, 35 ms entre passos → desce a tela inteira
        # numa velocidade confortável de leitura.
        step = 22
        pos = 0
        while pos < total - VIEWPORT["height"]:
            pos += step
            page.evaluate(f"window.scrollTo({{top: {pos}, behavior: 'instant'}})")
            page.wait_for_timeout(35)

        page.wait_for_timeout(1500)  # pausa no rodapé
        # Volta ao topo (opcional — fecha o loop visualmente)
        page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
        page.wait_for_timeout(800)

        context.close()  # finaliza o arquivo de vídeo
        browser.close()

    # Playwright nomeia o vídeo com hash aleatório — renomeia pra fixo
    videos = list(OUT_DIR.glob("*.webm"))
    if not videos:
        print("ERRO: nenhum vídeo gerado")
        return 1
    final = OUT_DIR / "video.webm"
    if final.exists():
        final.unlink()
    videos[0].rename(final)
    print(f"✓ Vídeo gravado: {final} ({final.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
