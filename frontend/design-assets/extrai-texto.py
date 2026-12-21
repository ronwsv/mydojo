# -*- coding: utf-8 -*-
"""Extrai todo o texto visível de +page.svelte para revisão humana.

Varre o arquivo caractere a caractere em vez de linha a linha: tags que
abrem numa linha e fecham noutra, comentários e o <style> final só somem
com isso. Cada bloco carrega o número da linha de origem — é por ele que
o texto revisado volta pro código.
"""
import re, unicodedata

SRC = '/var/www/mybusiness/frontend/src/routes/+page.svelte'
OUT = '/var/www/mybusiness/frontend/design-assets/texto-landing.txt'

s = open(SRC, encoding='utf-8').read()
linhas = s.split('\n')

# linha (1-based) de cada offset
linha_de = []
n = 1
for ch in s:
    linha_de.append(n)
    if ch == '\n':
        n += 1
linha_de.append(n)

# ── banners de seção ──────────────────────────────────────────────────
secoes = {}
for i, l in enumerate(linhas):
    m = re.match(r'^     ([A-ZÀ-Ú0-9][^\n]*)$', l)
    if m and i > 0 and re.match(r'^<!-- =+$', linhas[i - 1]):
        secoes[i + 1] = re.split(r'\s+—\s+', m.group(1).strip())[0]

def tem_letra(t):
    return any(unicodedata.category(c).startswith('L') for c in t)

def eh_path_svg(t):
    return bool(re.fullmatch(r'[MmLlHhVvCcSsQqTtAaZz0-9.,\-\s]+', t))

# ── 1. strings de dados do <script> ───────────────────────────────────
fim_script = next(i for i, l in enumerate(linhas) if l.startswith('</script>'))
dados = []
for i in range(fim_script):
    if re.match(r'^\s*import\b', linhas[i]) or " from '" in linhas[i]:
        continue
    for m in re.finditer(r"'((?:[^'\\]|\\.)*)'", linhas[i]):
        t = m.group(1).replace("\\'", "'")
        if len(t) < 3 or not tem_letra(t) or eh_path_svg(t):
            continue
        if ' ' not in t and not re.fullmatch(r'[A-ZÀ-Ú][a-zà-ú]+', t):
            continue                      # slugs, hrefs, classes, tokens
        dados.append((i + 1, t))

# ── 2. varredura do markup ────────────────────────────────────────────

def fim_tag(s, i):
    """Offset do '>' que realmente fecha a tag aberta em i, pulando
    aspas e {expressões} — `on:click={() => f()}` tem um '>' interno."""
    k, q, d = i + 1, None, 0
    while k < len(s):
        ch = s[k]
        if q:
            if ch == q and s[k - 1] != '\\':
                q = None
        elif ch in '"\'':
            q = ch
        elif ch == '{':
            d += 1
        elif ch == '}':
            d -= 1
        elif ch == '>' and d == 0:
            return k
        k += 1
    return -1

INLINE = {'strong', 'b', 'em', 'i', 'span', 'a', 'br', 'code', 'small', 'sup', 'sub'}
SEP = '\x00'                              # marca de fim de bloco

buf = []                                  # [(texto, linha)]
extras = []                               # alt= / placeholder=
i = s.index('\n', s.index('</script>'))   # começa após o </script>

while i < len(s):
    c = s[i]

    if c == '<':
        # comentário
        if s.startswith('<!--', i):
            j = s.find('-->', i)
            i = (j + 3) if j != -1 else len(s)
            buf.append((SEP, 0));  continue
        j = fim_tag(s, i)
        if j == -1:
            break
        tag = s[i:j + 1]
        nome = re.match(r'</?\s*([a-zA-Z][\w-]*)', tag)
        nome = nome.group(1).lower() if nome else ''

        # <style> e <script> internos: pula o conteúdo inteiro
        if nome in ('style', 'script') and not tag.startswith('</'):
            f = re.search(r'</\s*' + nome + r'\s*>', s[j:])
            i = (j + f.end()) if f else len(s)
            buf.append((SEP, 0));  continue

        for m in re.finditer(r'\b(alt|placeholder|aria-label)="([^"]+)"', tag):
            extras.append((linha_de[i], m.group(2), m.group(1)))

        if nome == 'br':
            buf.append((' ⏎ ', linha_de[i]))
        elif nome == 'span' and re.search(r'display:\s*block', tag):
            buf.append((' ⏎ ', linha_de[i]))   # span block = quebra visual
        elif nome in ('strong', 'b'):
            buf.append(('**', linha_de[i]))
        elif nome in ('em', 'i'):
            buf.append(('*', linha_de[i]))
        elif nome in ('span', 'a'):
            buf.append(('\x01', linha_de[i]))   # fronteira inline
        elif nome not in INLINE:
            buf.append((SEP, 0))
        i = j + 1
        continue

    if c == '{':                          # expressão svelte: pula balanceado
        d, k, q = 0, i, None
        while k < len(s):
            ch = s[k]
            if q:
                if ch == q and s[k - 1] != '\\':
                    q = None
            elif ch in '"\'`':
                q = ch
            elif ch == '{':
                d += 1
            elif ch == '}':
                d -= 1
                if d == 0:
                    k += 1;  break
            k += 1
        expr = s[i:k]
        # valor dinâmico no meio da frase vira ⟨…⟩ para não ser sobrescrito;
        # diretivas de bloco ({#each}, {/if}, {:else}) não viram nada
        if not re.match(r'\{\s*[#/:@]', expr) and "'" not in expr:
            buf.append(('⟨…⟩', linha_de[i]))
        for mm in re.finditer(r"'((?:[^'\\]|\\.)*)'", expr):
            tt = mm.group(1).replace("\\'", "'")
            if len(tt) > 3 and ' ' in tt and tem_letra(tt) and not eh_path_svg(tt):
                buf.append((SEP, 0))
                for ch2 in tt:
                    buf.append((ch2, linha_de[i]))
                buf.append((SEP, 0))
        i = k
        continue

    buf.append((c, linha_de[i]))
    i += 1

# ── 3. junta o buffer em blocos ───────────────────────────────────────
blocos, atual, ln = [], '', None
def flush():
    global atual, ln
    t = atual.replace('\x01', ' ')
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\s+([,.;:!?%)\]])', r'\1', t)
    t = re.sub(r'([(\[])\s+', r'\1', t)
    t = re.sub(r'\s+([*]{1,2})\s*(?=\S)', r' \1', t)
    if t and tem_letra(t) and len(t) > 1 and not eh_path_svg(t):
        blocos.append((ln, t, 'texto'))
    atual, ln = '', None

for txt, l in buf:
    if txt == SEP:
        flush()
    else:
        if ln is None and txt.strip():
            ln = l
        atual += txt
flush()

# alt/placeholder entram na ordem de linha
tudo = blocos + [(l, t, k) for l, t, k in extras]
tudo.sort(key=lambda r: r[0])

# ── 4. escreve ────────────────────────────────────────────────────────
def secao_de(l):
    at = 'TOPO DA PÁGINA'
    for k in sorted(secoes):
        if k <= l:
            at = secoes[k]
    return at

o = []
w = o.append
w('=' * 72)
w(' BAZAROF — TEXTO DA LANDING PAGE')
w('=' * 72)
w('')
w('Origem : src/routes/+page.svelte')
w('Trechos: %d' % (len(dados) + len(tudo)))
w('')
w('COMO EDITAR')
w('-' * 72)
w('  * Altere apenas o texto DEPOIS do marcador [L123].')
w('  * NÃO apague nem renumere os marcadores [L123] — é por eles que eu')
w('    devolvo cada trecho para o lugar certo no código.')
w('  * **negrito** marca o que aparece em negrito. Mantenha os asteriscos.')
w('  * ⏎ marca uma quebra de linha proposital no meio da frase.')
w('  * ⟨…⟩ é um valor que o sistema preenche sozinho (preço, ano). Mantenha')
w('    o símbolo na posição — se sumir, o valor some da página.')
w('  * Para remover um trecho, escreva EXCLUIR sozinho depois do marcador.')
w('  * Linhas iniciadas por # são anotações minhas — ignore.')
w('')
w('')
w('#' * 72)
w('# PARTE 1 — LISTAS E DADOS')
w('# (recursos, planos, FAQ e afins, definidos no topo do arquivo)')
w('#' * 72)
w('')
for l, t in dados:
    w('[L%d] %s' % (l, t))
w('')
w('')
w('#' * 72)
w('# PARTE 2 — CORPO DA PÁGINA, na ordem em que aparece')
w('#' * 72)

sec = None
for l, t, tipo in tudo:
    d = secao_de(l)
    if d != sec:
        sec = d
        w(''); w(''); w('─' * 72); w('  ' + d); w('─' * 72); w('')
    if tipo == 'alt':
        w('[L%d] (descrição da imagem, para leitor de tela) %s' % (l, t))
    elif tipo == 'aria-label':
        w('[L%d] (rótulo de acessibilidade) %s' % (l, t))
    elif tipo == 'placeholder':
        w('[L%d] (texto de exemplo dentro do campo) %s' % (l, t))
    else:
        w('[L%d] %s' % (l, t))
w('')
open(OUT, 'w', encoding='utf-8').write('\n'.join(o) + '\n')
print('escrito:', OUT)
print('dados:', len(dados), '| blocos:', len(tudo), '| seções:', len(secoes))
