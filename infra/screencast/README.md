# Screencast da landing

Gera o vídeo de demonstração do site vitrine (`bazarof.com.br/demo`) que
aparece na landing page, dentro do mockup de navegador.

## Setup (uma vez)

```bash
cd infra/screencast
python3 -m venv venv
venv/bin/pip install playwright
venv/bin/playwright install --with-deps chromium
# ffmpeg também é necessário: apt-get install -y ffmpeg
```

## Regravar

```bash
cd infra/screencast
venv/bin/python record_demo.py          # gera out/video.webm
cd out
ffmpeg -y -i video.webm -movflags +faststart -pix_fmt yuv420p \
  -vf "scale=1280:-2" -c:v libx264 -preset slow -crf 26 -an demo-tour.mp4
cp demo-tour.mp4 ../../../frontend/static/demo-tour.mp4
```

Depois: `docker compose restart frontend` e hard refresh na landing.

O `<video>` que consome o arquivo está em `frontend/src/routes/+page.svelte`,
seção "Veja por dentro".
