import json
import logging
import os
import urllib.request

logging.basicConfig(level=logging.INFO)

MODELO_GEMINI = "gemini-2.5-flash"


def chamar_api_gemini_com_json(prompt: str) -> dict:
  """Faz a requisição ao Gemini exigindo um retorno JSON estrito e seguro."""
  api_key = os.getenv("GOOGLE_API_KEY")
  if not api_key:
    raise ValueError("GOOGLE_API_KEY não encontrada no ambiente do GitHub.")

  url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODELO_GEMINI}:generateContent?key={api_key}"

  payload = {
      "contents": [{"parts": [{"text": prompt}]}],
      "generationConfig": {
          "temperature": 0.7,
          "responseMimeType": "application/json",
      },
  }

  data = json.dumps(payload).encode("utf-8")
  req = urllib.request.Request(
      url,
      data=data,
      headers={"Content-Type": "application/json"},
      method="POST",
  )

  with urllib.request.urlopen(req, timeout=50) as response:
    resultado = json.loads(response.read().decode("utf-8"))
    texto_resposta = resultado["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(texto_resposta.strip())


def processar_vaga_com_gemini(vaga: dict, data_postagem: str) -> dict:
  titulo_orig = vaga.get("titulo", "")
  desc_orig = vaga.get("descricao", "")
  link_vaga = vaga.get("link", "")
  fonte_vaga = vaga.get("fonte", "Portal de Empregos")

  prompt = f"""
    Você é um redator profissional focado no setor de transportes rodoviários no Brasil, escrevendo para o blog "O Estradeiro do Brasil".
    Sua tarefa é avaliar se a vaga abaixo é realmente voltada para motorista profissional, caminhão, carga ou transporte rodoviário/logística de estrada.
    Se for vaga de escritório sem ligação com estrada/carga/caminhão, motorista apenas de aplicativo urbano sem carga, ou outro setor fora do nicho, defina "e_motorista": false.

    REGRAS ANTI-PLÁGIO, QUALIDADE E SEO (quando "e_motorista": true):
1. NUNCA copie frases ou a estrutura da descrição original. Reescreva tudo com suas próprias palavras.
2. Crie um título claro, informativo, sem clickbait exagerado, entre 50 e 60 caracteres, começando pela palavra-chave principal (ex: tipo de vaga/CNH ou nome da empresa).
3. Escreva um texto completo e útil (mínimo de 250 palavras), usando apenas estas tags HTML: <p>, <h2>, <h3>, <ul>, <li>, <strong>. Não use markdown (```html).
4. Mantenha parágrafos curtos e escaneáveis (no máximo 3 a 4 linhas cada) e use subtítulos <h2>/<h3> e listas <ul><li> quando ajudar na leitura.
5. Inclua contexto do mercado de transporte, boas práticas na estrada e orientações para o candidato.
6. Inicie com: <p><strong>📅 Publicado em: {data_postagem}</strong></p>
7. Termine exatamente com este bloco:
       <p><strong>📋 Como se candidatar:</strong> Para conferir os requisitos completos e enviar seu currículo, acesse: <a href='{link_vaga}' target='_blank' rel='noopener'>Clique aqui para ir ao {fonte_vaga}</a>.</p>

    Dados da Vaga:
    Título: {titulo_orig}
    Fonte: {fonte_vaga}
    Descrição de referência: {desc_orig}

    Responda ESTRITAMENTE neste JSON:
    {{
        "e_motorista": true,
        "titulo_otimizado": "Título original da vaga aqui",
        "conteudo_html": "<p>...</p>"
    }}
    """
  try:
    dados = chamar_api_gemini_com_json(prompt)
    e_motorista = bool(dados.get("e_motorista", False))
    titulo_opt = (dados.get("titulo_otimizado") or "").strip()
    html_opt = (dados.get("conteudo_html") or "").strip()

    if not e_motorista or len(titulo_opt) < 8 or len(html_opt) < 200:
      return {"e_motorista": False, "titulo_otimizado": "", "conteudo_html": ""}

    return {
        "e_motorista": True,
        "titulo_otimizado": titulo_opt,
        "conteudo_html": html_opt,
    }
  except Exception as e:
    logging.error(f"Erro ao processar vaga estruturada: {e}")
    return {"e_motorista": False, "titulo_otimizado": "", "conteudo_html": ""}


def formatar_noticia_com_gemini(noticia: dict, data_postagem: str) -> dict:
  titulo_orig = noticia.get("titulo", "Atualização nas rodovias")
  texto_base = noticia.get("descricao", "")
  link_orig = noticia.get("link", "[https://oestradeirodobrasil.blogspot.com](https://oestradeirodobrasil.blogspot.com)")
  fonte_orig = noticia.get("fonte_original", "Portais do Setor")

  prompt = f"""
    Você é um jornalista especializado em transporte rodoviário, cargas, caminhões e estradas no Brasil, escrevendo para o blog "O Estradeiro do Brasil".
    Primeiro, avalie se o assunto principal trata de estrada, carga, caminhão ou transporte rodoviário/motoristas. Se for completamente fora desse tema, defina "relevante_nicho": false.

    REGRAS ANTI-PLÁGIO, QUALIDADE E SEO (quando "relevante_nicho": true):
1. NUNCA copie frases ou parágrafos do texto base. Extraia apenas os fatos (datas, locais, valores, regras, modelos) e reescreva tudo do zero.
2. Crie um título novo, claro e informativo (sem exageros em caixa alta), entre 50 e 60 caracteres, começando pela palavra-chave principal do assunto.
3. Escreva um artigo completo (entre 300 e 450 palavras) usando apenas <p>, <h2>, <h3>, <ul>, <li>, <strong>. Não use markdown (```html).
4. Mantenha parágrafos curtos e escaneáveis (no máximo 3 a 4 linhas cada).
5. Estruture com:
  - <p><strong>📅 Publicado em: {data_postagem}</strong></p>
  - Introdução explicando o assunto principal.
  - Seção com <h2>Detalhes e impacto na estrada</h2> e pontos em <ul><li> se fizer sentido.
  - Seção com <h2>O que o motorista deve observar</h2> trazendo dicas práticas de segurança e planejamento.
  - Encerramento citando a fonte: <p>Com informações de <a href='{link_orig}' target='_blank' rel='noopener'>{fonte_orig}</a>.</p>

    Dados Base:
    Título de referência: {titulo_orig}
    Fonte: {fonte_orig}
    Informações de referência: {texto_base}

    Responda ESTRITAMENTE neste JSON:
    {{
        "relevante_nicho": true,
        "titulo_otimizado": "Título original da matéria aqui",
        "conteudo_html": "<p>...</p>"
    }}
    """
  try:
    logging.info("Enviando notícia para redação original via Gemini...")
    dados = chamar_api_gemini_com_json(prompt)
    relevante = bool(dados.get("relevante_nicho", True))
    titulo_opt = (dados.get("titulo_otimizado") or "").strip()
    html_opt = (dados.get("conteudo_html") or "").strip()

    if not relevante:
      return {"relevante_nicho": False, "titulo_otimizado": "", "conteudo_html": ""}

    if len(titulo_opt) < 8 or len(html_opt) < 200:
      raise ValueError("Resposta da IA veio curta ou incompleta.")

    return {
        "relevante_nicho": True,
        "titulo_otimizado": titulo_opt,
        "conteudo_html": html_opt,
    }
  except Exception as e:
    logging.error(f"Erro ao processar notícia com Gemini: {e}")
    resumo_limpo = texto_base.strip() or (
        "Acompanhe os avisos de trânsito, condições das rodovias e"
        " recomendações de segurança antes de seguir viagem."
    )
    html_emergencia = f"""
        <p><strong>📅 Publicado em: {data_postagem}</strong></p>
        <p>{resumo_limpo}</p>
        <h3>Dica na estrada</h3>
        <p>Verifique as condições da via, previsão do tempo e manutenção preventiva do veículo antes de pegar a estrada.</p>
        <p>Com informações de <a href='{link_orig}' target='_blank' rel='noopener'>{fonte_orig}</a>.</p>
        """
    return {
        "relevante_nicho": True,
        "titulo_otimizado": f"Informativo para Motoristas: {titulo_orig}",
        "conteudo_html": html_emergencia,
    }
