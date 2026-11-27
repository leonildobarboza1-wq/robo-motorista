import html
import logging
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


def limpar_html_noticia(texto):
  """Remove tags HTML e entidades para entregar texto limpo."""
  if not texto:
    return ""
  texto_limpo = re.sub(r"<[^>]+>", " ", texto)
  texto_limpo = html.unescape(texto_limpo)
  return " ".join(texto_limpo.split()).strip()


def extrair_imagem_rss(item):
  """Tenta localizar URL de imagem em tags comuns de feeds RSS/Media."""
  # 1. Tag <enclosure url="..." type="image/..." />
  enclosure = item.find("enclosure")
  if enclosure is not None:
    url_enc = (enclosure.attrib.get("url") or "").strip()
    tipo_enc = (enclosure.attrib.get("type") or "").lower()
    if url_enc and ("image" in tipo_enc or not tipo_enc):
      return url_enc

  # 2. Tags com namespace (media:content, media:thumbnail, etc.)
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


def buscar_noticia_caminhoneiro():
  """Varre os portais de notícias em ordem e retorna a primeira notícia válida."""
  fontes = [
      {
          "nome": "Blog do Caminhoneiro",
          "url": "https://blogdocaminhoneiro.com/feed/",
      },
      {
          "nome": "Revista Caminhoneiro",
          "url": "https://revistacaminhoneiro.com.br/feed/",
      },
      {"nome": "Estradas.com.br", "url": "https://estradas.com.br/feed/"},
  ]

  for fonte in fontes:
    try:
      logging.info(f"Tentando buscar notícia no portal: {fonte['nome']}...")
      req = urllib.request.Request(fonte["url"], headers=HEADERS)
      with urllib.request.urlopen(req, timeout=15) as response:
        xml_data = response.read()

      root = ET.fromstring(xml_data)
      itens = root.findall(".//item")

      for item in itens[:5]:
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

        if titulo and link:
          texto_artigo, url_imagem = extrair_dados_artigo(link, imagem_rss)
          conteudo_base = (
              texto_artigo if len(texto_artigo) > 200 else descricao
          )

          if len(conteudo_base) > 80:
            logging.info(
                f"Sucesso! Notícia capturada de {fonte['nome']}: {titulo[:40]}..."
            )
            return {
                "titulo": titulo,
                "link": link,
                "descricao": conteudo_base,
                "fonte_original": fonte["nome"],
                "url_imagem": url_imagem,
            }
    except Exception as e:
      logging.error(f"Falha ao ler o feed do {fonte['nome']}: {e}")

  logging.warning(
      "Todas as fontes de notícias falharam. Usando fallback informativo"
      " estático."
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
          " para os motoristas profissionais pelas rodovias do Brasil."
      ),
      "fonte_original": "Sistema Interno",
      "url_imagem": "",
  }
