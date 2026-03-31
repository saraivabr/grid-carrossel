# Grid Carrossel — Instagram Grid + Carousel Generator

Gera **3 posts para o grid do Instagram**, onde cada post é um **carrossel** com múltiplos slides.

O slide 1 de cada carrossel é uma fatia de uma imagem panorâmica contínua (gerada via Gemini AI), formando uma composição visual no grid. Os slides seguintes são conteúdo textual gerado via Pillow.

## Como funciona

```
┌─────────────┬─────────────┬─────────────┐
│   Post 3    │   Post 2    │   Post 1    │  ← Grid do Instagram
│  (esquerda) │  (centro)   │  (direita)  │
├─────────────┼─────────────┼─────────────┤
│ Slide 1:    │ Slide 1:    │ Slide 1:    │  ← Panorâmica cortada (Gemini)
│  capa       │  capa       │  capa       │
│ Slide 2:    │ Slide 2:    │ Slide 2:    │  ← Conteúdo (Pillow)
│  conteúdo   │  conteúdo   │  conteúdo   │
│ Slide 3:    │ Slide 3:    │ Slide 3:    │
│  conteúdo   │  conteúdo   │  conteúdo   │
│ ...         │ ...         │ ...         │
└─────────────┴─────────────┴─────────────┘
```

**Formato:** 1080x1440 (3:4) — máximo espaço no feed.

**Panorâmica:** Gerada em ratio 9:4 (= 3 painéis de 3:4) para corte perfeito sem barras pretas.

## Setup

```bash
pip install -r requirements.txt
export GEMINI_API_KEY=sua_chave_aqui
```

## Uso

```bash
# Gerar com tema e fotos de referência
python generate.py \
  --tema temas/recomecar.json \
  --output ./output \
  --refs "WHITE T-SHIRT:refs/foto1.jpg" "BLACK TURTLENECK:refs/foto2.jpg" "BLACK T-SHIRT:refs/foto3.jpg"

# Múltiplas API keys (failover automático)
export GEMINI_API_KEYS=key1,key2,key3
python generate.py --tema temas/recomecar.json --output ./output
```

## Criar um novo tema

Crie um JSON em `temas/` seguindo a estrutura:

```json
{
  "name": "Nome do Tema",
  "slug": "slug-do-tema",
  "accent_color": [255, 215, 0],
  "brand": "Sua Marca",
  "gemini_prompt": "Prompt para gerar a imagem panorâmica...",
  "posts": {
    "post3": { "slides": [...] },
    "post2": { "slides": [...] },
    "post1": { "slides": [...] }
  }
}
```

### Blocos disponíveis para slides

| Tipo | Campos | Descrição |
|------|--------|-----------|
| `tag` | `text` | Label pequeno centralizado |
| `heading` | `text`, `size` (huge/big/med/hero), `accent` | Título bold |
| `body` | `text`, `muted` | Texto corpo |
| `line` | `width` | Linha horizontal decorativa |
| `verse` | `text`, `ref` | Card de versículo/citação |
| `small` | `text`, `muted` | Texto pequeno |

Todos os blocos aceitam `margin` (espaçamento abaixo).

### Ordem de upload no Instagram

Para que o grid fique correto:

1. Publique `post3` primeiro (aparece na esquerda)
2. Depois `post2` (centro)
3. Por último `post1` (direita)

Cada post deve ser publicado como **carrossel** contendo todos os seus slides.

## Exemplo de resultado

O tema `recomecar.json` gera 13 slides (5 + 4 + 4) sobre recomeço e fé, com:
- Capa panorâmica: tempestade → rendição → nascer do sol dourado
- Slides internos: histórias bíblicas de Noé, Rute, Moisés e Pedro
- CTA final com versículo

## Requisitos

- Python 3.10+
- Gemini API key (modelo `gemini-3.1-flash-image-preview`)
- macOS (Futura/Helvetica) ou Linux (DejaVu Sans) para fontes do sistema
