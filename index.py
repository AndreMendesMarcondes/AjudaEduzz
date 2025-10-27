import os
import re
import time
import json # NOVO: Importa o módulo json
from urllib.parse import urljoin

import scrapy
from scrapy.crawler import CrawlerProcess
from bs4 import BeautifulSoup
import yt_dlp  # for YouTube downloads

# Optional PDF backends
PDF_BACKENDS = {
    "pdfkit": None,
    "weasyprint": None,
}

try:
    import pdfkit  # type: ignore
    PDF_BACKENDS["pdfkit"] = pdfkit
except Exception:
    pass

try:
    from weasyprint import HTML  # type: ignore
    from weasyprint import default_url_fetcher
    PDF_BACKENDS["weasyprint"] = HTML
except Exception:
    pass


START_URLS = [
    "https://ajuda.eduzz.com/hc/pt-br/articles/37876032184987-como-adicionar-legendas-no-safevideo",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4403015162139-o-que-%C3%A9-um-infoproduto-e-como-cadastrar-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4402880123931-como-cadastrar-um-produto-f%C3%ADsico-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4402880379163-como-cadastrar-um-evento-na-blinket",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4402887066267-como-criar-e-publicar-um-curso-no-nutror",
    "https://ajuda.eduzz.com/hc/pt-br/articles/1260807626429-como-cadastrar-servi%C3%A7os-online-myeduzz",

    # # 🟩 Minha conta e cadastro
    "https://ajuda.eduzz.com/hc/pt-br/articles/39265711915803-como-solicitar-a-troca-de-titularidade-da-conta-na-eduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/36647007835803-como-configurar-senha-e-seguran%C3%A7a-no-eduzz-conta-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/34572928067483-como-cancelar-uma-assinatura-na-store-store",
    "https://ajuda.eduzz.com/hc/pt-br/articles/32399436675995-como-fazer-login-sem-senha",
    "https://ajuda.eduzz.com/hc/pt-br/articles/27143090027419-como-solicitar-meu-kit-de-reconhecimento-do-programa-elite",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4407884646171-como-alterar-meu-nome-ou-raz%C3%A3o-social-cadastrado-na-plataforma",

    # # 🟨 Pagamento
    "https://ajuda.eduzz.com/hc/pt-br/articles/31830138141979-por-que-a-valida%C3%A7%C3%A3o-de-seguran%C3%A7a-pode-ser-solicitada-na-finaliza%C3%A7%C3%A3o-da-compra-checkout-sun",
    "https://ajuda.eduzz.com/hc/pt-br/articles/31262663043995-o-que-%C3%A9-e-como-funciona-o-nome-exibido-na-fatura-de-cart%C3%A3o-do-meu-cliente-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/25690547871515-o-que-fazer-quando-h%C3%A1-suspeitas-de-clonagem-de-cart%C3%A3o-de-cr%C3%A9dito",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4408955665051-como-cadastrar-e-gerenciar-minha-conta-banc%C3%A1ria-no-app-eduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/1260807398070-como-cadastrar-dados-banc%C3%A1rios-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/1260806910969-como-funciona-o-pagamento-por-pix",

    # # 🟥 Reembolso e Cancelamento
    "https://ajuda.eduzz.com/hc/pt-br/articles/35337063047451-como-moderar-minhas-solicita%C3%A7%C3%B5es-de-reembolso-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/34503102460955-como-solicitar-o-reembolso-para-um-cliente-no-novo-servi%C3%A7o-de-solicita%C3%A7%C3%B5es-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/34175176026523-quais-s%C3%A3o-as-regras-gerais-de-reembolso-eduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/32859697767963-como-prevenir-e-gerenciar-reembolsos-ap%C3%B3s-a-entrega-do-e-book",
    "https://ajuda.eduzz.com/hc/pt-br/articles/4409072315035-como-posso-solicitar-o-reembolso-da-minha-compra-myeduzz",
    "https://ajuda.eduzz.com/hc/pt-br/articles/35043314385435-como-solicitar-o-reembolso-da-minha-compra-no-novo-servi%C3%A7o-de-solicita%C3%A7%C3%B5es-myeduzz",

    "https://ajuda.eduzz.com/vendi-pela-eduzz",
    "https://ajuda.eduzz.com/comprei-pela-eduzz",
    "https://ajuda.eduzz.com/d%C3%BAvidas-frequentes",
    "https://ajuda.eduzz.com/sou-novo-aqui"
]


def sanitize_filename(name: str, maxlen: int = 180) -> str:
    name = re.sub(r"\s+", " ", name).strip()
    # Remove filesystem-dangerous characters
    name = re.sub(r"[\\/:*?\"<>|]", "_", name)
    # Collapse underscores
    name = re.sub(r"_+", "_", name)
    # Limit length
    if len(name) > maxlen:
        name = name[:maxlen].rstrip()
    # Ensure not empty
    return name or "arquivo"


class EduzzArticlesSpider(scrapy.Spider):
    name = "eduzz_articles"
    allowed_domains = ["ajuda.eduzz.com"]
    start_urls = START_URLS
    
    # NOVO: Lista para armazenar o manifesto de arquivos
    file_manifest = []

    custom_settings = {
        # Be polite
        "DOWNLOAD_DELAY": 0.3,
        "AUTOTHROTTLE_ENABLED": True,
        "AUTOTHROTTLE_START_DELAY": 0.5,
        "AUTOTHROTTLE_MAX_DELAY": 4.0,
        "AUTOTHROTTLE_TARGET_CONCURRENCY": 2.0,
        # Avoid getting blocked by setting a common UA
        "USER_AGENT": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        # Disable Telnet
        "TELNETCONSOLE_ENABLED": False,
        # Retry on transient errors
        "RETRY_TIMES": 3,
        # Logging
        "LOG_LEVEL": "INFO",
    }
    
    # NOVO: Método para salvar o JSON ao fechar o crawler
    def closed(self, reason):
        """Salva a lista de arquivos em um JSON ao finalizar o crawler."""
        manifest_path = "arquivo_manifesto.json"
        
        try:
            with open(manifest_path, "w", encoding="utf-8") as f:
                # Usa ensure_ascii=False para garantir caracteres especiais (como acentuação)
                json.dump(self.file_manifest, f, indent=4, ensure_ascii=False) 
            self.logger.info("Manifesto de arquivos salvo com sucesso em: %s", os.path.abspath(manifest_path))
        except Exception as e:
            self.logger.error("Erro ao salvar o manifesto de arquivos JSON: %s", e)


    def parse(self, response: scrapy.http.Response):
        page_url = response.url

        # 1) If this is an article, parse it
        if "/articles/" in page_url:
            # Mantive seu fluxo original
            yield from self.parse_article(response)

        # 2) Discover links
        for href in response.css('a::attr(href)').getall():
            if not href:
                continue
            href = urljoin(response.url, href)
            if not href.startswith("https://ajuda.eduzz.com"):
                continue

            # Follow links that look like articles or category/section indexes
            if "/articles/" in href or "/hc/" in href or href in START_URLS or href.endswith('/'):
                yield scrapy.Request(href, callback=self.parse)

    def parse_article(self, response: scrapy.http.Response):
        title, content_html = self._extract_title_body(response)
        if not title:
            self.logger.warning("No title found for %s", response.url)
            return

        if not content_html:
            self.logger.warning("No content found for %s", response.url)
            return

        # Wrap minimal HTML for PDF rendering
        full_html = f"""
        <!doctype html>
        <html lang="pt-BR">
        <head>
          <meta charset="utf-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1" />
          <style>
            body {{ font-family: Arial, Helvetica, sans-serif; line-height: 1.5; font-size: 14px; color: #111; }}
            h1 {{ font-size: 22px; margin: 0 0 16px; }}
            h2, h3, h4 {{ margin: 18px 0 8px; }}
            p {{ margin: 10px 0; }}
            img {{ max-width: 100%; height: auto; }}
            pre, code {{ background: #f5f5f5; padding: 8px; border-radius: 4px; display: block; white-space: pre-wrap; }}
            table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
            th, td {{ border: 1px solid #ddd; padding: 6px; }}
            .meta {{ font-size: 12px; color: #666; margin-bottom: 12px; }}
          </style>
        </head>
        <body>
            <h1>{self._escape_html(title)}</h1>
            <div class="meta">Fonte: <a href="{response.url}">{response.url}</a> — Gerado em {time.strftime('%Y-%m-%d %H:%M:%S')}</div>
            <article>
              {content_html}
            </article>
        </body>
        </html>
        """

        # -------- Detectar vídeos --------
        soup = BeautifulSoup(content_html, "html.parser")
        has_video, youtube_src = self._detect_video(soup)

        # -------- PDF primeiro; HTML fallback só se PDF falhar --------
        pdf_saved, pdf_path = self._save_pdf(title, full_html) # ATUALIZADO: Recebe o path

        if pdf_saved:
            # NOVO: Registra o PDF
            self.file_manifest.append({
                "nome": sanitize_filename(title),
                "tipo": "pdf",
                "path": pdf_path,
                "url": response.url
            })
        else:
            # Salvar HTML APENAS quando PDF falhar
            os.makedirs("output_html", exist_ok=True)
            filename_base = sanitize_filename(title)
            html_fallback_path = os.path.join("output_html", f"{filename_base}.html")
            with open(html_fallback_path, "w", encoding="utf-8") as f:
                f.write(full_html)
            self.logger.info("HTML (fallback de PDF) salvo: %s", html_fallback_path)
            
            # NOVO: Registra o HTML de fallback do PDF
            self.file_manifest.append({
                "nome": filename_base,
                "tipo": "html_pdf_fallback", # Tipo diferente para diferenciar
                "path": os.path.abspath(html_fallback_path),
                "url": response.url
            })


        # -------- Vídeos --------
        if youtube_src:
            # Tentar baixar YouTube e salvar em ./videos/
            video_downloaded = False
            video_path = None
            try:
                os.makedirs("videos", exist_ok=True)

                embed_url = youtube_src
                if "embed/" in embed_url:
                    video_id = embed_url.split("embed/")[1].split("?")[0]
                    video_url = f"https://youtu.be/{video_id}"
                else:
                    video_url = embed_url

                self.logger.info("Baixando vídeo do YouTube: %s", video_url)
                
                # NOVO: Hook para capturar o caminho final do vídeo
                final_video_path = []
                def hook(d):
                    if d['status'] == 'finished' and 'filename' in d:
                        # Este é o caminho final do arquivo mesclado
                        final_video_path.append(d['filename'])

                ydl_opts = {
                    "format": "bestvideo+bestaudio/best",
                    "merge_output_format": "mp4",
                    "outtmpl": os.path.join("videos", f"{sanitize_filename(title)} - %(title)s.%(ext)s"),
                    "noplaylist": True,
                    "quiet": True,
                    "progress_hooks": [hook], # Adiciona o hook
                }
                
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([video_url])

                self.logger.info("✅ Vídeo YouTube baixado com sucesso em ./videos/")
                video_downloaded = True
                
                if final_video_path:
                    video_path = os.path.abspath(final_video_path[0])
                    
            except Exception as e:
                self.logger.error("Erro ao baixar vídeo do YouTube: %s", e)
                # Se falhar, tratar como "tem vídeo e não conseguiu baixar" => jogar HTML em output_with_videos
                html_vid_path = self._save_html_to_output_with_videos(title, full_html)
                
                # NOVO: Registra o HTML com vídeo (YouTube falhou)
                self.file_manifest.append({
                    "nome": sanitize_filename(title),
                    "tipo": "html_video_fallback",
                    "path": html_vid_path,
                    "url": response.url
                })
            
            # NOVO: Registra o vídeo do YouTube baixado
            if video_downloaded and video_path:
                # O 'nome' aqui usa o título do artigo para ser consistente, 
                # mesmo que o nome do arquivo tenha mais detalhes.
                self.file_manifest.append({
                    "nome": sanitize_filename(title), 
                    "tipo": "video",
                    "path": video_path,
                    "url": response.url
                })

        else:
            # Se tem vídeo e não é YouTube (ex.: SafeVideo), salvar HTML em ./output_with_videos/
            if has_video:
                html_vid_path = self._save_html_to_output_with_videos(title, full_html)
                
                # NOVO: Registra o HTML com vídeo (vídeo não-baixável/SafeVideo)
                self.file_manifest.append({
                    "nome": sanitize_filename(title),
                    "tipo": "html_video",
                    "path": html_vid_path,
                    "url": response.url
                })

    # --- Helpers -----------------------------------------------------------------
    @staticmethod
    def _escape_html(text: str) -> str:
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;")
        )

    @staticmethod
    def _detect_video(soup: BeautifulSoup):
        """Retorna (has_video: bool, youtube_src: Optional[str])"""
        youtube_src = None
        has_video = False

        # iframes
        for iframe in soup.find_all("iframe"):
            src = (iframe.get("src") or "").strip()
            if not src:
                continue
            if "youtube" in src or "youtu.be" in src:
                youtube_src = src
                has_video = True
                break
            # qualquer outro iframe também conta como vídeo embutido
            has_video = has_video or ("video" in src or "player" in src)

        # tags <video> nativas
        if soup.find("video"):
            has_video = True

        return has_video, youtube_src

    def _extract_title_body(self, response: scrapy.http.Response):
        title = (
            response.css("h1.article-title::text").get()
            or response.css("article h1::text").get()
            or response.css("h1::text").get()
        )

        body_html = (
            response.css("div.article-body").get()
            or response.css("div.hs-kb-content").get()
            or response.css("article").get()
        )

        if not body_html:
            candidates = response.css("div, section").getall()
            body_html = max(candidates, key=len) if candidates else None

        content_html = None
        if body_html:
            soup = BeautifulSoup(body_html, "html.parser")

            # Remove elementos que não queremos
            remove_selectors = [
                "script", "style", "nav", "header", "footer", "svg",
                ".hs-kb-breadcrumb-container",
                "aside.hs-kb-sidebar"
            ]

            for selector in remove_selectors:
                for tag in soup.select(selector):
                    tag.decompose()

            # Remove <h1> duplicado do conteúdo interno
            h1_inside = soup.find("h1")
            if h1_inside:
                h1_inside.decompose()

            content_html = str(soup)

        if title:
            title = title.strip()

        return title, content_html

    # ATUALIZADO: Retorna (sucesso: bool, path: str | None)
    def _save_pdf(self, title: str, html: str) -> tuple[bool, str | None]:
        """Tenta gerar PDF. Retorna (True se conseguiu, path | False se não, None)."""
        os.makedirs("output_pdfs", exist_ok=True)
        filename = sanitize_filename(title) + ".pdf"
        path = os.path.join("output_pdfs", filename)

        # Tenta pdfkit
        try:
            if PDF_BACKENDS["pdfkit"] is not None:
                config = None
                wkhtml = os.environ.get("WKHTMLTOPDF")
                if wkhtml:
                    config = PDF_BACKENDS["pdfkit"].configuration(wkhtmltopdf=wkhtml)
                PDF_BACKENDS["pdfkit"].from_string(html, path, configuration=config)
                self.logger.info("PDF salvo (pdfkit): %s", path)
                return True, os.path.abspath(path) # Retorna caminho absoluto
        except Exception as e:
            self.logger.warning("pdfkit falhou: %s", e)

        # Tenta WeasyPrint
        try:
            if PDF_BACKENDS["weasyprint"] is not None:
                PDF_BACKENDS["weasyprint"](string=html).write_pdf(path)
                self.logger.info("PDF salvo (WeasyPrint): %s", path)
                return True, os.path.abspath(path) # Retorna caminho absoluto
        except Exception as e:
            self.logger.error("WeasyPrint falhou: %s", e)

        # Sem PDF
        self.logger.error("Nenhum backend de PDF disponível/funcional para: %s", title)
        return False, None

    # ATUALIZADO: Retorna o path completo
    def _save_html_to_output_with_videos(self, title: str, full_html: str) -> str:
        """Salva HTML na pasta output_with_videos para páginas com vídeo que NÃO conseguimos baixar. Retorna o path completo."""
        os.makedirs("output_with_videos", exist_ok=True)
        html_vid_path = os.path.join("output_with_videos", sanitize_filename(title) + ".html")
        with open(html_vid_path, "w", encoding="utf-8") as f:
            f.write(full_html)
        self.logger.info("HTML salvo em output_with_videos (vídeo não baixado): %s", html_vid_path)
        return os.path.abspath(html_vid_path) # Retorna caminho absoluto


if __name__ == "__main__":
    process = CrawlerProcess()
    process.crawl(EduzzArticlesSpider)
    process.start()