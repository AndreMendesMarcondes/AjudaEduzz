import os
import re
import time
import json
from urllib.parse import urljoin

import scrapy
from scrapy.crawler import CrawlerProcess
from bs4 import BeautifulSoup
import yt_dlp
import glob 
import shutil 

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
    from weasyprint import HTML, default_url_fetcher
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

#URLS DE TESTE
# START_URLS = [
#     "https://ajuda.eduzz.com/hc/pt-br/articles/10998191185179-como-configurar-categorias-na-sua-escola-alpaclass",
#     "https://ajuda.eduzz.com/hc/pt-br/articles/18570212118811-como-alterar-a-logo-da-minha-p%C3%A1gina",
#     "https://ajuda.eduzz.com/hc/pt-br/articles/37876032184987-como-adicionar-legendas-no-safevideo"
# ]


def sanitize_filename(name: str, maxlen: int = 180) -> str:
    # 1. Troca todos os underscores por espaço
    name = name.replace("_", " ") 
    
    # 2. Remove caracteres perigosos e o percentual de codificação, substituindo por espaço
    # Mantém hífens ('-') e espaços normais para legibilidade
    name = re.sub(r"[\\/:*?\"<>|%]", " ", name)
    
    # 3. Reduz múltiplos espaços para um único espaço
    name = re.sub(r"\s+", " ", name).strip()
    
    # 4. Limpa espaços e hífens do final para evitar artefatos como ' - ' ou ' ' no final
    name = name.rstrip(" -").strip()
    
    if len(name) > maxlen:
        name = name[:maxlen].rstrip()
        
    # Limpeza final
    name = name.rstrip(" -").strip()
    
    return name or "arquivo"


def get_unique_video_filename(base_title: str, directory: str = "videos", ext: str = ".mp4") -> str:
    base_name = sanitize_filename(base_title)
    
    # Exemplo: videos/Nome do Artigo.mp4
    path_template = os.path.join(directory, f"{base_name}{ext}")

    if not os.path.exists(path_template):
        return path_template

    # Se já existir, tenta adicionar contador
    counter = 1
    while True:
        new_base_name = f"{base_name}_{counter}"
        new_path = os.path.join(directory, f"{new_base_name}{ext}")
        if not os.path.exists(new_path):
            return new_path
        counter += 1


class EduzzArticlesSpider(scrapy.Spider):
    name = "eduzz_articles"
    allowed_domains = ["ajuda.eduzz.com"]
    start_urls = START_URLS
    
    file_manifest = []
    downloaded_video_urls = set()
    processed_article_urls = set() 

    custom_settings = {
        "DOWNLOAD_DELAY": 0.3,
        "AUTOTHROTTLE_ENABLED": True,
        "AUTOTHROTTLE_START_DELAY": 0.5,
        "AUTOTHROTTLE_MAX_DELAY": 4.0,
        "AUTOTHROTTLE_TARGET_CONCURRENCY": 2.0,
        "USER_AGENT": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "TELNETCONSOLE_ENABLED": False,
        "RETRY_TIMES": 3,
        "LOG_LEVEL": "INFO",
        "DUPEFILTER_CLASS": "scrapy.dupefilters.RFPDupeFilter",
        "HTTPCACHE_ENABLED": True,
    }
    
    def closed(self, reason):
        """Salva a lista de arquivos em um JSON ao finalizar o crawler."""
        manifest_path = "arquivo_manifesto.json"
        
        try:
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(self.file_manifest, f, indent=4, ensure_ascii=False) 
            self.logger.info("Manifesto de arquivos (PDFs e Vídeos de Sucesso) salvo com sucesso em: %s", os.path.abspath(manifest_path))
        except Exception as e:
            self.logger.error("Erro ao salvar o manifesto de arquivos JSON: %s", e)


    def parse(self, response: scrapy.http.Response):
        page_url = response.url

        if "/articles/" in page_url:
            yield from self.parse_article(response)

        for href in response.css('a::attr(href)').getall():
            if not href:
                continue
            href = urljoin(response.url, href)
            if not href.startswith("https://ajuda.eduzz.com"):
                continue

            if "/articles/" in href or "/hc/" in href or href in START_URLS or href.endswith('/'):
                yield scrapy.Request(href, callback=self.parse)

    def parse_article(self, response: scrapy.http.Response):
        article_url = response.url
        
        # DEDUPLICAÇÃO DE ARTIGO: Se esta URL já foi processada, pula
        if article_url in self.processed_article_urls:
            self.logger.debug("Artigo já processado: %s. Pulando registro.", article_url)
            yield
            return

        try:
            title, content_html = self._extract_title_body(response)
            if not title or not content_html:
                self.logger.warning("Título ou conteúdo não encontrado para %s", response.url)
                yield 
                return

            # --- PREPARAÇÃO DO HTML ---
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

            # -------- 1. PDF (SEMPRE) --------
            pdf_saved, pdf_path = self._save_pdf(title, full_html) 

            if pdf_saved:
                # REGISTRA PDF NO MANIFESTO
                self.file_manifest.append({
                    "nome": sanitize_filename(title),
                    "tipo": "pdf",
                    "path": pdf_path,
                    "url": article_url
                })
            # else: Nao registra HTML de fallback de PDF no manifesto


            # -------- 2. Vídeos --------
            soup = BeautifulSoup(content_html, "html.parser")
            has_video, youtube_src = self._detect_video(soup)
            
            video_is_handled = False # Flag para saber se precisamos de fallback HTML

            if youtube_src:
                video_downloaded = False
                video_url = self._extract_youtube_url(youtube_src)
                
                # VERIFICAÇÃO DE DUPLICAÇÃO DE URL
                if video_url in self.downloaded_video_urls:
                    self.logger.info("Vídeo já baixado/processado (URL duplicada): %s. Pulando.", video_url)
                    video_downloaded = True 
                    video_is_handled = True # Já foi baixado em outro momento, entao está ok.
                
                else:
                    # Tentar baixar
                    try:
                        os.makedirs("videos", exist_ok=True)
                        self.logger.info("Tentando baixar vídeo do YouTube: %s", video_url)
                        
                        final_video_path_from_hook = []
                        
                        def hook(d):
                            if d['status'] == 'finished' and 'filename' in d:
                                final_video_path_from_hook.append(os.path.abspath(d['filename']))
                        
                        # Obtém o caminho final limpo e único ANTES do download
                        final_path = get_unique_video_filename(title, directory="videos", ext=".mp4")

                        ydl_opts = {
                            "format": "bestvideo+bestaudio/best",
                            "merge_output_format": "mp4",
                            "outtmpl": final_path, 
                            "noplaylist": True,
                            "quiet": True,
                            "progress_hooks": [hook],
                        }
                        
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([video_url])

                        if os.path.exists(final_path): # Simplifica a verificação de sucesso
                            video_path = final_path
                            video_downloaded = True
                            video_is_handled = True
                            # Adiciona URL ao set APENAS no sucesso
                            self.downloaded_video_urls.add(video_url) 
                            self.logger.info("✅ Vídeo YouTube baixado e nomeado com sucesso: %s", video_path)
                        else:
                            raise Exception("yt-dlp download falhou: arquivo não foi gerado no caminho esperado.")
                            
                    except Exception as e:
                        self.logger.error("Erro ao baixar vídeo do YouTube para URL %s: %s", video_url, e)
                        video_downloaded = False
                
                # Regra: Se o vídeo baixou, registra. Se falhou, salva o HTML (MAS NÃO REGISTRA NO MANIFESTO).
                if video_downloaded and 'video_path' in locals():
                    # REGISTRA VÍDEO NO MANIFESTO (SUCESSO)
                    self.file_manifest.append({
                        "nome": sanitize_filename(title), 
                        "tipo": "video",
                        "path": video_path,
                        "url": article_url
                    })
                # else: O vídeo falhou, salva o HTML de fallback, mas não registra no manifesto
                elif not video_downloaded:
                    self._save_html_to_output_with_failed_videos(title, full_html)

            else:
                # Se tem vídeo e não é YouTube (ex.: SafeVideo), salva HTML em ./output_with_failed_videos/ (MAS NÃO REGISTRA NO MANIFESTO)
                if has_video:
                    self._save_html_to_output_with_failed_videos(title, full_html)
            
            # Marca o artigo como processado para evitar duplicação no JSON.
            self.processed_article_urls.add(article_url)
            
            yield
                    
        except Exception as e:
            self.logger.error("ERRO GERAL no processamento do artigo %s: %s", response.url, e)
            yield

    # --- Helpers -----------------------------------------------------------------
    
    @staticmethod
    def _extract_youtube_url(embed_url: str) -> str:
        if "embed/" in embed_url:
            video_id = embed_url.split("embed/")[1].split("?")[0]
            return f"https://youtu.be/{video_id}"
        return embed_url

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

        for iframe in soup.find_all("iframe"):
            src = (iframe.get("src") or "").strip()
            if not src:
                continue
            if "youtube" in src or "youtu.be" in src:
                youtube_src = src
                has_video = True
                break
            has_video = has_video or ("video" in src or "player" in src)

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

            remove_selectors = [
                "script", "style", "nav", "header", "footer", "svg",
                ".hs-kb-breadcrumb-container",
                "aside.hs-kb-sidebar"
            ]

            for selector in remove_selectors:
                for tag in soup.select(selector):
                    tag.decompose()

            h1_inside = soup.find("h1")
            if h1_inside:
                h1_inside.decompose()

            content_html = str(soup)

        if title:
            title = title.strip()

        return title, content_html

    def _save_pdf(self, title: str, html: str) -> tuple[bool, str | None]:
        """Tenta gerar PDF. Retorna (True se conseguiu, path | False se não, None)."""
        os.makedirs("output_pdfs", exist_ok=True)
        filename = sanitize_filename(title) + ".pdf"
        path = os.path.join("output_pdfs", filename)

        try:
            if PDF_BACKENDS["pdfkit"] is not None:
                config = None
                wkhtml = os.environ.get("WKHTMLTOPDF")
                if wkhtml:
                    config = PDF_BACKENDS["pdfkit"].configuration(wkhtmltopdf=wkhtml)
                PDF_BACKENDS["pdfkit"].from_string(html, path, configuration=config)
                self.logger.info("PDF salvo (pdfkit): %s", path)
                return True, os.path.abspath(path)
        except Exception as e:
            self.logger.warning("pdfkit falhou: %s", e)

        try:
            if PDF_BACKENDS["weasyprint"] is not None:
                base_url = self.start_urls[0] 
                PDF_BACKENDS["weasyprint"](
                    string=html,
                    base_url=base_url, 
                    url_fetcher=default_url_fetcher
                ).write_pdf(path)
                self.logger.info("PDF salvo (WeasyPrint): %s", path)
                return True, os.path.abspath(path)
        except Exception as e:
            self.logger.error("WeasyPrint falhou: %s", e)

        self.logger.error("Nenhum backend de PDF disponível/funcional para: %s", title)
        return False, None

    def _save_html_to_output_with_failed_videos(self, title: str, full_html: str) -> str:
        """Salva HTML na pasta output_with_failed_videos. Retorna o path completo."""
        os.makedirs("output_with_failed_videos", exist_ok=True)
        html_vid_path = os.path.join("output_with_failed_videos", sanitize_filename(title) + ".html")
        with open(html_vid_path, "w", encoding="utf-8") as f:
            f.write(full_html)
        self.logger.info("HTML salvo em output_with_failed_videos (vídeo não baixado): %s", html_vid_path)
        return os.path.abspath(html_vid_path)


if __name__ == "__main__":
    process = CrawlerProcess()
    process.crawl(EduzzArticlesSpider)
    process.start()