import html
import logging
import random
import re
import urllib.request
import xml.etree.ElementTree as ET

logging.basicConfig(level=logging.INFO)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    ),
}

FONTES_NACIONAIS = [
    {
        "nome": "Blog do Caminhoneiro",
        "url": "https://blogdocaminhoneiro.com/feed/",
        "escopo": "nacional",
    },
    {
        "nome": "Revista Caminhoneiro",
        "url": "https://revistacaminhoneiro.com.br/feed/",
        "escopo": "nacional",
    },
    {
        "nome": "Estradas.com.br",
        "url": "https://estradas.com.br/feed/",
        "escopo": "nacional",
    },
    {
        "nome": "Brasil Caminhoneiro",
        "url": "https://brasilcaminhoneiro.com.br/feed/",
        "escopo": "nacional",
    },
]

FONTES_INTERNACIONAIS = [
    {
        "nome": "TruckersReport",
        "url": "https://www.thetruckersreport.com/feed/",
        "escopo": "internacional (EUA/global)",
    },
    {
        "nome": "Overdrive Online",
        "url": "https://www.overdriveonline.com/feed/",
        "escopo": "internacional (EUA/global)",
    },
    {
        "nome": "Transport Topics",
        "url": "https://www.ttnews.com/rss.xml",
        "escopo": "internacional (EUA/global)",
    },
]


def limpar_html_noticia(texto):
  """Remove tags HTML e entidades para entregar texto limpo."""
  if not texto:
    return ""
  texto_limpo = re.sub(r"<[^>]+>", " ", texto)
  texto_limpo = html.unescape(texto_limpo)
  return " ".join(texto_limpo.split()).strip()


def extrair_imagem_rss(item):
  """Tenta localizar URL de imagem em tags comuns de feeds RSS/Media."""
  enclosure = item.find("enclosure")
  if enclosure is not None:
    url_enc = (enclosure.attrib.get("url") or "").strip()
    tipo_enc = (enclosure.attrib.get("type") or "").lower()
    if url_enc and ("image" in tipo_enc or not tipo_enc):
      return url_enc

  for elem in item.iter():
    tag_local = elem.tag.split("}")[-1].lower()
    if tag_local in ("content", "thumbnail", "image"):
      url_media = (elem.attrib.get("url") or "").strip()
      if url_media.startswith(("http://", "https://")):
        return url_media

  return ""


def extrair_og_image_html(pagina_html):
  """Extrai a imagem principal da página via meta tag og:image."""
  if not pagina_html:
    return ""
  match = re.search(
      r'<meta[^>]+(?:property|name)=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
      pagina_html,
      flags=re.IGNORECASE,
  )
  if not match:
    match = re.search(
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']og:image["\']',
        pagina_html,
        flags=re.IGNORECASE,
    )
  if match:
    return html.unescape(match.group(1)).strip()
  return ""


def extrair_dados_artigo(url, imagem_rss=""):
  """Acessa o link da notícia e extrai o texto principal e a og:image (se houver)."""
  try:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
      pagina = resp.read().decode("utf-8", errors="ignore")

    imagem_final = imagem_rss or extrair_og_image_html(pagina)

    pagina_sem_blocos = re.sub(
        r"<(script|style|nav|header|footer)[^>]*>.*?</\1>",
        "",
        pagina,
        flags=re.DOTALL | re.IGNORECASE,
    )
    paragrafos = re.findall(
        r"<p[^>]*>(.*?)</p>", pagina_sem_blocos, flags=re.DOTALL | re.IGNORECASE
    )

    textos_validos = []
    for p in paragrafos:
      limpo = limpar_html_noticia(p)
      if len(limpo) > 60 and "cookies" not in limpo.lower():
        textos_validos.append(limpo)

    conteudo_completo = "\n\n".join(textos_validos)[:3500]
    return conteudo_completo, imagem_final
  except Exception as e:
    logging.warning(f"Não foi possível extrair o artigo completo de {url}: {e}")
    return "", imagem_rss


def buscar_noticia_caminhoneiro(itens_vistos=None):
  """Varre fontes nacionais e internacionais e retorna uma notícia válida."""
  vistos_set = set(item.lower().strip() for item in (itens_vistos or []))

  nacionais = list(FONTES_NACIONAIS)
  internacionais = list(FONTES_INTERNACIONAIS)
  random.shuffle(nacionais)
  random.shuffle(internacionais)

  # Prioriza nacionais, mas alterna uma fonte internacional no meio para dar variedade
  fontes_ordenadas = []
  for idx, fonte_nac in enumerate(nacionais):
    fontes_ordenadas.append(fonte_nac)
    if idx == 1 and internacionais:
      fontes_ordenadas.append(internacionais.pop(0))
  fontes_ordenadas.extend(internacionais)

  for fonte in fontes_ordenadas:
    try:
      logging.info(
          f"Tentando buscar notícia no portal: {fonte['nome']} ({fonte['escopo']})..."
      )
      req = urllib.request.Request(fonte["url"], headers=HEADERS)
      with urllib.request.urlopen(req, timeout=15) as response:
        xml_data = response.read()

      root = ET.fromstring(xml_data)
      itens = root.findall(".//item")
      random.shuffle(itens[:8]) if len(itens) > 1 else None

      for item in itens[:8]:
        titulo_node = item.find("title")
        link_node = item.find("link")
        desc_node = item.find("description")

        titulo = (
            titulo_node.text.strip()
            if (titulo_node is not None and titulo_node.text)
            else ""
        )
        link = (
            link_node.text.strip()
            if (link_node is not None and link_node.text)
            else ""
        )
        descricao = (
            limpar_html_noticia(desc_node.text)
            if (desc_node is not None and desc_node.text)
            else ""
        )
        imagem_rss = extrair_imagem_rss(item)

        if not titulo or not link:
          continue

        if link.lower() in vistos_set or titulo.lower() in vistos_set:
          continue

        texto_artigo, url_imagem = extrair_dados_artigo(link, imagem_rss)
        conteudo_base = texto_artigo if len(texto_artigo) > 200 else descricao

        if len(conteudo_base) > 80:
          logging.info(
              f"Sucesso! Notícia capturada de {fonte['nome']}: {titulo[:45]}..."
          )
          return {
              "titulo": titulo,
              "link": link,
              "descricao": conteudo_base,
              "fonte_original": f"{fonte['nome']} ({fonte['escopo']})",
              "url_imagem": url_imagem,
          }
    except Exception as e:
      logging.warning(f"Falha ao ler o feed de {fonte['nome']}: {e}")

  logging.warning(
      "Nenhuma notícia inédita encontrada nas fontes. Usando fallback"
      " informativo."
  )
  return {
      "titulo": (
          "Cuidados essenciais com a manutenção do caminhão antes de pegar a"
          " estrada"
      ),
      "link": "https://blogdocaminhoneiro.com",
      "descricao": (
          "Fazer a checagem dos freios, óleo do motor, suspensão e calibração"
          " dos pneus evita acidentes e garante uma viagem muito mais segura"
          " para os motoristas profissionais pelas rodovias."
      ),
      "fonte_original": "Sistema Interno",
      "url_imagem": "",
  }
