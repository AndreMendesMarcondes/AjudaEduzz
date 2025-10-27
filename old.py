"""
Eduzz Help Center scraper (HTML version + JSON log):
- Crawls starting URLs and follows any link containing '/articles/'
- Extracts the article title and body content
- Cleans unwanted tags (script/style/nav/header/footer/svg)
- Removes <aside class="hs-kb-sidebar">, <div class="hs-kb-breadcrumb-container">
  and anything below <strong>Saiba mais</strong>
- Detects articles with videos (<iframe> or <video>) and saves them separately
- Generates JSON file listing all saved articles (name, path, link)

Usage:
    pip install scrapy beautifulsoup4
    python eduzz_help_center_html_spider.py

Output:
    ./output_html/<sanitized-title>.html
    ./output_with_videos/<sanitized-title>.html
    ./output_json/articles.json
"""

import os
import re
import time
import json
from urllib.parse import urljoin

import scrapy
from scrapy.crawler import CrawlerProcess
from bs4 import BeautifulSoup


# ----------------------------------------------------------
# CONFIGURAÇÕES
# ----------------------------------------------------------
START_URLS = [
    "https://ajuda.eduzz.com/hc/pt-br/articles/37876032184987-como-adicionar-legendas-no-safevideo",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4403015162139-o-que-%C3%A9-um-infoproduto-e-como-cadastrar-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4402880123931-como-cadastrar-um-produto-f%C3%ADsico-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4402880379163-como-cadastrar-um-evento-na-blinket",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4402887066267-como-criar-e-publicar-um-curso-no-nutror",
    "https://ajuda.eduzz.com/hc/pt-br/articles/1260807626429-como-cadastrar-servi%C3%A7os-online-myeduzz",

    # 🟩 Minha conta e cadastro
    "https://ajuda.eduzz.com/hc/pt-br/articles/39265711915803-como-solicitar-a-troca-de-titularidade-da-conta-na-eduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/36647007835803-como-configurar-senha-e-seguran%C3%A7a-no-eduzz-conta-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/34572928067483-como-cancelar-uma-assinatura-na-store-store",
    "https://ajuda.eduzz.com/hc/pt-br/articles/32399436675995-como-fazer-login-sem-senha",
    "https://ajuda.eduzz.com/hc/pt-br/articles/27143090027419-como-solicitar-meu-kit-de-reconhecimento-do-programa-elite",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4407884646171-como-alterar-meu-nome-ou-raz%C3%A3o-social-cadastrado-na-plataforma",

    # 🟨 Pagamento
    "https://ajuda.eduzz.com/hc/pt-br/articles/31830138141979-por-que-a-valida%C3%A7%C3%A3o-de-seguran%C3%A7a-pode-ser-solicitada-na-finaliza%C3%A7%C3%A3o-da-compra-checkout-sun",
    "https://ajuda.eduzz.com/hc/pt-br/articles/31262663043995-o-que-%C3%A9-e-como-funciona-o-nome-exibido-na-fatura-de-cart%C3%A3o-do-meu-cliente-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/25690547871515-o-que-fazer-quando-h%C3%A1-suspeitas-de-clonagem-de-cart%C3%A3o-de-cr%C3%A9dito",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4408955665051-como-cadastrar-e-gerenciar-minha-conta-banc%C3%A1ria-no-app-eduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/1260807398070-como-cadastrar-dados-banc%C3%A1rios-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/1260806910969-como-funciona-o-pagamento-por-pix",

    # 🟥 Reembolso e Cancelamento
    "https://ajuda.eduzz.com/hc/pt-br/articles/35337063047451-como-moderar-minhas-solicita%C3%A7%C3%B5es-de-reembolso-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/34503102460955-como-solicitar-o-reembolso-para-um-cliente-no-novo-servi%C3%A7o-de-solicita%C3%A7%C3%B5es-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/34175176026523-quais-s%C3%A3o-as-regras-gerais-de-reembolso-eduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/32859697767963-como-prevenir-e-gerenciar-reembolsos-ap%C3%B3s-a-entrega-do-e-book",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4409072315035-como-posso-solicitar-o-reembolso-da-minha-compra-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/35043314385435-como-solicitar-o-reembolso-da-minha-compra-no-novo-servi%C3%A7o-de-solicita%C3%A7%C3%B5es-myeduzz",

    "https://ajuda.eduzz.com/vendi-pela-eduzz",
    "https://ajuda.eduzz.com/comprei-pela-eduzz",
    "https://ajuda.eduzz.com/d%C3%BAvidas-frequentes",
    "https://ajuda.eduzz.com/sou-novo-aqui",
]


def sanitize_filename(name: str, maxlen: int = 180) -> str:
    """Remove caracteres inválidos de nomes de arquivos."""
    name = re.sub(r"\s+", " ", name).strip()
    name = re.sub(r"[\\/:*?\"<>|]", "_", name)
    name = re.sub(r"_+", "_", name)
    return name[:maxlen] or "arquivo"


# ----------------------------------------------------------
# SPIDER PRINCIPAL
# ----------------------------------------------------------
class EduzzArticlesSpider(scrapy.Spider):
    name = "eduzz_articles"
    allowed_domains = ["ajuda.eduzz.com"]
    start_urls = START_URLS

    # Lista de artigos processados
    articles_data = []

    custom_settings = {
        "DOWNLOAD_DELAY": 0.3,
        "AUTOTHROTTLE_ENABLED": True,
        "AUTOTHROTTLE_START_DELAY": 0.5,
        "AUTOTHROTTLE_MAX_DELAY": 4.0,
        "AUTOTHROTTLE_TARGET_CONCURRENCY": 2.0,
        "USER_AGENT": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        ),
        "TELNETCONSOLE_ENABLED": False,
        "RETRY_TIMES": 3,
        "LOG_LEVEL": "INFO",
    }

    # ------------------------------------------
    def parse(self, response):
        """Segue links e processa artigos."""
        page_url = response.url

        # 1) Se for artigo, processa
        if "/articles/" in page_url:
            yield from self.parse_article(response)

        # 2) Segue links para achar mais artigos
        for href in response.css('a::attr(href)').getall():
            if not href:
                continue
            href = urljoin(response.url, href)
            if not href.startswith("https://ajuda.eduzz.com"):
                continue

            if "/articles/" in href or "/hc/" in href or href in START_URLS or href.endswith("/"):
                yield scrapy.Request(href, callback=self.parse)

    # ------------------------------------------
    def parse_article(self, response):
        """Extrai título e corpo do artigo, e salva como HTML limpo."""
        title, content_html, has_video = self._extract_title_body(response)
        if not title or not content_html:
            self.logger.warning(f"⚠️ Sem conteúdo em {response.url}")
            return

        html = f"""
        <!doctype html>
        <html lang="pt-BR">
        <head>
          <meta charset="utf-8">
          <title>{self._escape_html(title)}</title>
          <style>
            body {{ font-family: Arial, Helvetica, sans-serif; line-height: 1.5; font-size: 14px; color: #111; }}
            h1 {{ font-size: 22px; margin-bottom: 16px; }}
            p {{ margin: 10px 0; }}
            img, video, iframe {{ max-width: 100%; height: auto; }}
            pre, code {{ background: #f5f5f5; padding: 8px; border-radius: 4px; display: block; white-space: pre-wrap; }}
            table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
            th, td {{ border: 1px solid #ddd; padding: 6px; }}
            .meta {{ font-size: 12px; color: #666; margin-bottom: 12px; }}
          </style>
        </head>
        <body>
           <h1>{self._escape_html(title)}</h1>
           <div class="meta">
             Fonte: <a href="{response.url}">{response.url}</a> — Gerado em {time.strftime('%Y-%m-%d %H:%M:%S')}
           </div>
           <article>{content_html}</article>
        </body>
        </html>
        """

        folder = "output_with_videos" if has_video else "output_html"
        path = self._save_html(title, html, folder)

        # Adiciona ao JSON de saída
        self.articles_data.append({
            "name": title.strip(),
            "path": os.path.abspath(path),
            "link": response.url
        })

    # ------------------------------------------
    def _extract_title_body(self, response):
        """Extrai título, corpo e detecta se há vídeos."""
        title = (
            response.css("h1.article-title::text").get()
            or response.css("article h1::text").get()
            or response.css("h1::text").get()
        )

        body_html = (
            response.css("div.article-body").get()
            or response.css("div.article__body").get()
            or response.css("article .zd-article, .zd-article").get()
        )

        if not body_html:
            candidates = response.css("div, section").getall()
            body_html = max(candidates, key=len) if candidates else None

        if not body_html:
            return title, None, False

        # --- LIMPEZA DO HTML ---
        soup = BeautifulSoup(body_html, "html.parser")

        for tag in soup(["script", "style", "nav", "header", "footer", "svg"]):
            tag.decompose()

        for tag in soup.select("aside.hs-kb-sidebar, div.hs-kb-breadcrumb-container"):
            tag.decompose()

        saiba = soup.find("strong", string=re.compile(r"saiba mais", re.I))
        if saiba:
            for elem in list(saiba.parent.find_all_next()):
                elem.decompose()

        has_video = bool(soup.find_all(["iframe", "video"]))

        return title.strip() if title else None, str(soup), has_video

    # ------------------------------------------
    def _save_html(self, title: str, html: str, folder: str):
        """Salva artigo em arquivo HTML local e retorna o caminho completo."""
        os.makedirs(folder, exist_ok=True)
        filename = sanitize_filename(title) + ".html"
        path = os.path.join(folder, filename)

        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        self.logger.info(f"💾 HTML salvo: {path}")
        return path

    # ------------------------------------------
    def closed(self, reason):
        """Gera o arquivo JSON ao finalizar o spider."""
        os.makedirs("output_json", exist_ok=True)
        json_path = os.path.join("output_json", "articles.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(self.articles_data, f, ensure_ascii=False, indent=2)
        self.logger.info(f"🧾 JSON gerado com {len(self.articles_data)} artigos: {json_path}")

    # ------------------------------------------
    @staticmethod
    def _escape_html(text: str) -> str:
        """Evita problemas com caracteres especiais no título."""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;")
        )


# ----------------------------------------------------------
# EXECUÇÃO
# ----------------------------------------------------------
if __name__ == "__main__":
    process = CrawlerProcess()
    process.crawl(EduzzArticlesSpider)
    process.start()
