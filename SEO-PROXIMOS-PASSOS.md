# SEO — passos manuais pendentes

> Atualizado em 31/08/2026, depois da rodada que corrigiu metas, alinhou os
> planos, instalou analytics e criou o blog.
>
> Substitui a parte ainda aberta de `SEO-PASSOS-MANUAIS.md`. Tudo aqui exige
> login em painel externo, por isso não dá para automatizar.

## Contexto: o que já está funcionando

Os crawlers estão vindo. Contagem no log do Caddy (`/var/log/caddy/bazarof-front.log`):

| Crawler | Acessos |
|---|---|
| Googlebot | 298 |
| GPTBot (OpenAI) | 261 |
| Bingbot | 156 |
| Applebot | 128 |
| OAI-SearchBot | 58 |
| meta-externalagent | 31 |
| anthropic | 4 |

Para conferir de novo depois:

```bash
sudo tail -5000 /var/log/caddy/bazarof-front.log \
  | grep -oiE "googlebot|bingbot|gptbot|oai-searchbot|perplexitybot|claudebot|applebot" \
  | sort | uniq -c | sort -rn
```

---

## 1. Bing Webmaster Tools — a maior lacuna

**Por que é prioridade:** o ChatGPT Search usa o índice do Bing. O GPTBot já
passou 261 vezes no site, mas isso alimenta treino/fetch, não o índice de
busca. Sem o Bing, o Bazarof não aparece quando alguém pergunta no ChatGPT
com busca ativada.

- [ ] Entrar em https://www.bing.com/webmasters
- [ ] **Add site** → `https://bazarof.com.br`
- [ ] Usar **"Import from Google Search Console"** — o GSC já está verificado,
      então isso pula a verificação e importa o sitemap de uma vez
- [ ] Confirmar que o sitemap `https://bazarof.com.br/sitemap.xml` aparece
- [ ] Em **URL Submission**, submeter manualmente: `/`, `/precos`, `/faq`,
      `/blog` e o primeiro artigo

## 2. Google Search Console — reindexar o que mudou

A propriedade já está verificada e o sitemap submetido. Falta pedir
reindexação das páginas que mudaram hoje:

- [ ] **URL Inspection** → `https://bazarof.com.br/` → **Request indexing**
      (title e description mudaram)
- [ ] Repetir para `/precos` (nome do plano e preço mudaram)
- [ ] Repetir para `/blog` e `/blog/cobrar-aluno-atrasado-sem-estragar-a-relacao` (novos)
- [ ] Em **Performance**, anotar impressões e cliques de hoje para comparar em 30 dias

## 3. Perplexity e Claude — fetch sob demanda

Nenhum dos dois aparece no log com volume relevante (só 4 acessos "anthropic").
Eles não crawleiam continuamente: buscam quando alguém pede. Provocar o fetch:

- [ ] No Perplexity: `Leia https://bazarof.com.br/llms-full.txt e me explique o Bazarof`
- [ ] No Perplexity: `Quais são os planos e preços do Bazarof? Consulte https://bazarof.com.br/precos`
- [ ] No ChatGPT com busca web ativada: `O que é o Bazarof? Acesse https://bazarof.com.br/llms.txt`
- [ ] Em 24–48h, refazer sem passar a URL e conferir se a resposta cita o
      nome correto, **Bazarof Professor** e **R$ 97/mês**

**Atenção ao validar:** até hoje esses arquivos diziam "Bazarof Complete" e
"preço cheio R$ 197". Se a resposta ainda trouxer isso, é cache antigo — não
é erro do site.

## 4. Validadores

- [ ] **Rich Results Test** (https://search.google.com/test/rich-results) —
      testar a home, `/precos`, `/faq` e o artigo do blog.
      O artigo deve reconhecer **Article** e **BreadcrumbList**.
- [ ] **Schema.org Validator** (https://validator.schema.org) — 0 erros
- [ ] **opengraph.xyz** — conferir preview de compartilhamento
- [ ] Colar o link do artigo no WhatsApp e ver se o card renderiza

## 5. Analytics — já instalado, falta o acesso

O Umami está rodando e coletando. Só o painel ainda não tem endereço público.

- [ ] Criar A record `analytics` → `187.127.251.125` no registro.br
- [ ] Esperar propagar e abrir `https://analytics.bazarof.com.br`
      (o Caddy emite o certificado sozinho no primeiro acesso)
- [ ] Enquanto o DNS não propaga, acessar por túnel:
      `ssh -L 3091:127.0.0.1:3091 usuario@187.127.251.125` → `http://localhost:3091`

Login: `admin`. A senha foi trocada da padrão (`umami`, que é pública) e está
guardada em `.env` na raiz junto das credenciais do serviço.

## 6. Próximas pautas do blog

O blog está no ar com um artigo. Os artigos são escritos no painel
super-admin, em **Blog** (`/admin/blog`), com checklist de SEO/IA, FAQ e capa.
Publicar já coloca o artigo no índice, no sitemap, no RSS (`/blog/feed.xml`) e
no `llms.txt`/`llms-full.txt`, e avisa o Bing via IndexNow — sem build.

Pautas alinhadas ao público-alvo (professor cansado de administrar no
improviso, que trava na hora de cobrar e não tem previsibilidade):

- [ ] Quanto você realmente ganha por mês dando aula particular
- [ ] Contrato para aula particular: preciso mesmo?
- [ ] O que fazer quando o aluno some sem avisar
- [ ] Reajuste anual sem perder aluno
- [ ] Quantos alunos você aguenta antes de virar bagunça

Cada uma ataca uma busca real e uma pergunta que professor faz para IA. Vale
manter o mesmo tom do primeiro texto: nomear a dor, explicar a causa, dar um
roteiro e só então mencionar o produto.

## Cadência sugerida

| Quando | O quê |
|---|---|
| Semanal | Olhar o Umami: páginas mais vistas, origem do tráfego |
| Quinzenal | Publicar um artigo novo |
| Mensal | Search Console: consultas, impressões, CTR, páginas indexadas |
| Trimestral | Reconferir se preço, nome de plano e recursos batem entre site, JSON-LD e `llms.txt` |

A última linha é a que mais importa: foi exatamente essa divergência que
deixou o site anunciando um plano inexistente por meses.
