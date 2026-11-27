from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import json
import logging
import os
import random
import smtplib
import sys
import urllib.request
import zoneinfo

from filtro_ia import formatar_noticia_com_gemini, processar_vaga_com_gemini
from scrapers_noticias import buscar_noticia_caminhoneiro
from scrapers_vagas import (
    buscar_indeed,
    buscar_jooble,
    buscar_simplyhired,
    buscar_trabalhabrasil,
)

logging.basicConfig(level=logging.INFO)
ARQUIVO_HISTORICO = "historico_postados.json"


def carregar_historico() -> set:
  """Carrega chaves (título/link) já postadas anteriormente."""
  if not os.path.exists(ARQUIVO_HISTORICO):
    return set()
  try:
    with open(ARQUIVO_HISTORICO, "r", encoding="utf-8") as f:
      dados = json.load(f)
      return set(item.lower().strip() for item in dados if isinstance(item, str))
  except Exception as e:
    logging.warning(f"Não foi possível ler {ARQUIVO_HISTORICO}: {e}")
    return set()


def salvar_no_historico(historico: set, chave: str) -> None:
  """Salva nova chave no histórico limitando aos últimos 500 registros."""
  chave_limpa = chave.lower().strip()
  if not chave_limpa:
    return
  lista = [x for x in historico if x != chave_limpa]
  lista.append(chave_limpa)
  lista = lista[-500:]
  with open(ARQUIVO_HISTORICO, "w", encoding="utf-8") as f:
    json.dump(lista, f, ensure_ascii=False, indent=2)


def obter_ultimos_titulos_rss(blog_url_base: str) -> list:
  """Fallback opcional via feed público do Blogger (sem autenticação)."""
  if not blog_url_base:
    return []
  feed_url = blog_url_base.rstrip("/") + "/feeds/posts/default?alt=json&max-results=20"
  try:
    req = urllib.request.Request(feed_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
      data = json.loads(resp.read().decode("utf-8"))
      entries = data.get("feed", {}).get("entry", [])
      titulos = []
      for entry in entries:
        t = entry.get("title", {}).get("$t", "").lower().strip()
        if t:
          titulos.append(t)
      return titulos
  except Exception as e:
    logging.warning(f"Não foi possível ler feed público do blog: {e}")
    return []


def obter_imagem_hd_estrada() -> str:
  """Retorna uma imagem dinâmica do Unsplash focada em estradas e caminhões."""
  ids_imagens = [
      "1519003722824-194d4455a60c",
      "1586528116311-ad8dd3c8310d",
      "1544620347-c4fd4a3d5957",
      "1506015391300-4802dc74de2e",
      "1469854523086-cc02fe5d8800",
      "1512917774080-9991f1c4c750",
      "1511919884226-fd3cad34687c",
      "1563720223185-11003d516935",
      "1559297436-26f18a8cf444",
      "1508873696983-2df5c92063c7",
  ]
  foto_id = random.choice(ids_imagens)
  rand_seed = random.randint(100, 9999)
  return f"https://images.unsplash.com/photo-{foto_id}?auto=format&fit=crop&w=1200&q=85&sig={rand_seed}"


def publicar_no_blogger_por_email(
    remetente: str, senha_app: str, destino_blogger: str, titulo: str, conteudo_html: str
) -> None:
  """Envia a postagem por e-mail via SMTP do Gmail para o endereço secreto do Blogger."""
  msg = MIMEMultipart("alternative")
  msg["From"] = remetente
  msg["To"] = destino_blogger
  msg["Subject"] = titulo
  msg.attach(MIMEText(conteudo_html, "html", "utf-8"))

  with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as servidor:
    servidor.login(remetente, senha_app)
    servidor.send_message(msg)
  logging.info("E-mail enviado com sucesso para o Blogger!")


def main():
  api_key_gemini = os.getenv("GOOGLE_API_KEY")
  email_remetente = os.getenv("EMAIL_REMETENTE")
  email_senha_app = os.getenv("EMAIL_SENHA_APP")
  email_blogger = os.getenv("EMAIL_BLOGGER")
  blog_url = os.getenv("BLOG_URL", "https://oestradeirodobrasil.blogspot.com")

  if not all([api_key_gemini, email_remetente, email_senha_app, email_blogger]):
    logging.error(
        "ERRO CRÍTICO: Faltam Secrets (GOOGLE_API_KEY, EMAIL_REMETENTE, EMAIL_SENHA_APP ou EMAIL_BLOGGER)."
    )
    sys.exit(1)

  historico = carregar_historico()
  titulos_rss = obter_ultimos_titulos_rss(blog_url)
  vistos = historico.union(titulos_rss)
  logging.info(f"Itens já registrados no histórico/feed: {len(vistos)}")

  fuso_br = zoneinfo.ZoneInfo("America/Sao_Paulo")
  agora = datetime.now(fuso_br).strftime("%d/%m/%Y às %H:%M")

  titulo_final = ""
  conteudo_final = ""
  chave_item = ""

  # 1. Carrossel de vagas
  lista_fontes_vagas = [
      buscar_indeed,
      buscar_simplyhired,
      buscar_jooble,
      buscar_trabalhabrasil,
  ]
  logging.info("Varrendo fontes de vagas em busca de novidades...")

  for buscar_fonte in lista_fontes_vagas:
    try:
      vagas_da_fonte = buscar_fonte() or []
    except Exception as err:
      logging.warning(f"Aviso ao buscar fonte de vagas: {err}")
      continue

    for vaga in vagas_da_fonte:
      titulo_vaga = (vaga.get("titulo") or "").strip()
      link_vaga = (vaga.get("link") or "").strip()
      titulo_lower = titulo_vaga.lower()

      if not titulo_vaga:
        continue

      ja_existe = any(
          titulo_lower == item or (len(titulo_lower) > 10 and titulo_lower in item)
          or (link_vaga and link_vaga.lower() == item)
          for item in vistos
      )
      if ja_existe:
        continue

      try:
        dados_ia = processar_vaga_com_gemini(vaga, agora)
      except Exception as e_ia:
        logging.warning(f"Falha na IA para vaga '{titulo_vaga}': {e_ia}")
        continue

      if dados_ia and dados_ia.get("e_motorista"):
        titulo_final = dados_ia["titulo_otimizado"]
        conteudo_final = dados_ia["conteudo_html"]
        chave_item = link_vaga or titulo_lower
        logging.info(f"Vaga selecionada: {titulo_final}")
        break

    if titulo_final:
      break

  # 2. Plano B: Notícias
  if not titulo_final:
    logging.warning("Nenhuma vaga inédita encontrada. Ativando Plano B de Notícias...")
    try:
      noticia_bruta = buscar_noticia_caminhoneiro()
      if not noticia_bruta:
        raise Exception("Nenhuma notícia válida retornada pelo scraper.")

      chave_noticia = (
          noticia_bruta.get("link") or noticia_bruta.get("titulo") or ""
      ).strip().lower()
      dados_noticia = formatar_noticia_com_gemini(noticia_bruta, agora)
      titulo_final = dados_noticia["titulo_otimizado"]
      conteudo_final = dados_noticia["conteudo_html"]
      chave_item = chave_noticia or titulo_final.lower()
    except Exception as e_noticia:
      logging.error(f"Erro ao processar o Plano B de Notícias: {e_noticia}")
      sys.exit(1)

  # 3. Imagem + Rodapé
  url_imagem_item = ""
if vaga_selecionada:
  url_imagem_item = (vaga_selecionada.get("url_imagem") or "").strip()
elif noticia_bruta:
  url_imagem_item = (noticia_bruta.get("url_imagem") or "").strip()

if imagem_valida_e_acessivel(url_imagem_item):
  bloco_imagem_html = f"""
    <p align="center"><img src="{url_imagem_item}" alt="{titulo_final}" style="max-width:100%; height:auto; margin:15px 0; border-radius:5px;"></p>
    """
  conteudo_final = bloco_imagem_html + conteudo_final
    <br><hr>
    <p><small><i>Post verificado e atualizado automaticamente via inteligência artificial em {agora}.</i></small></p>
    """

  # 4. Publicação via E-mail e atualização do histórico
  try:
    logging.info(f"Enviando postagem ao Blogger via e-mail: '{titulo_final}'")
    publicar_no_blogger_por_email(
        email_remetente, email_senha_app, email_blogger, titulo_final, conteudo_final
    )
    salvar_no_historico(historico, chave_item)
    logging.info("Fluxo diário finalizado com sucesso!")
  except Exception as erro_final:
    logging.error(f"Falha crítica no envio final: {erro_final}")
    sys.exit(1)


if __name__ == "__main__":
  main()
