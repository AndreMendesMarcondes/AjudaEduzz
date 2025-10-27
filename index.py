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
    "https://ajuda.eduzz.com/hc/pt-br/articles/10998191185179-como-configurar-categorias-na-sua-escola-alpaclass",
    "https://ajuda.eduzz.com/hc/pt-br/articles/18570212118811-como-alterar-a-logo-da-minha-p%C3%A1gina",
    "https://ajuda.eduzz.com/hc/pt-br/articles/37876032184987-como-adicionar-legendas-no-safevideo",
]


def sanitize_filename(name: str, maxlen: int = 180) -> str:
    name = re.sub(r"\s+", " ", name).strip()
    name = re.sub(r"[\\/:*?\"<>|%]", "_", name)
    name = re.sub(r"_+", "_", name)
    name = name.rstrip('_').strip() 
    if len(name) > maxlen:
        name = name[:maxlen].rstrip()
    return name or "arquivo"


# ATUALIZADA: Função para garantir nome de arquivo de vídeo único com contador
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
    # NOVO: Conjunto para rastrear URLs de vídeo que já foram baixadas
    downloaded_video_urls = set()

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
            self.logger.info("Manifesto de arquivos salvo com sucesso em: %s", os.path.abspath(manifest_path))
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
                self.file_manifest.append({
                    "nome": sanitize_filename(title),
                    "tipo": "pdf",
                    "path": pdf_path,
                    "url": response.url
                })
            else:
                # PDF FALHOU: Salva HTML como fallback de PDF
                os.makedirs("output_html", exist_ok=True)
                filename_base = sanitize_filename(title)
                html_fallback_path = os.path.join("output_html", f"{filename_base}.html")
                with open(html_fallback_path, "w", encoding="utf-8") as f:
                    f.write(full_html)
                self.logger.info("HTML (fallback de PDF) salvo: %s", html_fallback_path)
                
                self.file_manifest.append({
                    "nome": filename_base,
                    "tipo": "html_pdf_fallback", 
                    "path": os.path.abspath(html_fallback_path),
                    "url": response.url
                })


            # -------- 2. Vídeos --------
            soup = BeautifulSoup(content_html, "html.parser")
            has_video, youtube_src = self._detect_video(soup)

            if youtube_src:
                video_downloaded = False
                video_url = self._extract_youtube_url(youtube_src)
                
                # NOVO: VERIFICAÇÃO DE DUPLICAÇÃO DE URL
                if video_url in self.downloaded_video_urls:
                    self.logger.info("Vídeo já baixado/processado (URL duplicada): %s. Pulando.", video_url)
                    # Não registra nada nem tenta o fallback HTML
                    video_downloaded = True 
                
                else:
                    # Tentar baixar
                    try:
                        os.makedirs("videos", exist_ok=True)
                        self.logger.info("Tentando baixar vídeo do YouTube: %s", video_url)
                        
                        final_video_path_from_hook = []
                        
                        def hook(d):
                            if d['status'] == 'finished' and 'filename' in d:
                                final_video_path_from_hook.append(os.path.abspath(d['filename']))
                        
                        # NOVO: Obtém o caminho final limpo e único ANTES do download
                        final_path = get_unique_video_filename(title, directory="videos", ext=".mp4")

                        ydl_opts = {
                            "format": "bestvideo+bestaudio/best",
                            "merge_output_format": "mp4",
                            "outtmpl": final_path, # Usa o nome final desejado
                            "noplaylist": True,
                            "quiet": True,
                            "progress_hooks": [hook],
                        }
                        
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([video_url])

                        if final_video_path_from_hook and os.path.exists(final_path):
                            video_path = final_path
                            video_downloaded = True
                            # NOVO: Adiciona URL ao set APENAS no sucesso
                            self.downloaded_video_urls.add(video_url) 
                            self.logger.info("✅ Vídeo YouTube baixado e nomeado com sucesso: %s", video_path)
                        else:
                            raise Exception("yt-dlp download falhou: arquivo não foi gerado no caminho esperado.")
                            
                    except Exception as e:
                        self.logger.error("Erro ao baixar vídeo do YouTube para URL %s: %s", video_url, e)
                        video_downloaded = False
                
                # Regra: Se o vídeo baixou, registra. Se falhou, salva o HTML de fallback.
                if video_downloaded and 'video_path' in locals():
                    self.file_manifest.append({
                        "nome": sanitize_filename(title), 
                        "tipo": "video",
                        "path": video_path,
                        "url": response.url
                    })
                elif not video_downloaded:
                    # O vídeo falhou (ou não tentou download por ser duplicado, mas não foi baixado na primeira vez)
                    # O `if video_url in self.downloaded_video_urls` já cuida do caso de sucesso duplicado.
                    # Aqui, apenas tratamos a falha real (vídeo_downloaded == False)
                    html_vid_path = self._save_html_to_output_with_videos(title, full_html)
                    self.file_manifest.append({
                        "nome": sanitize_filename(title),
                        "tipo": "html_video_fallback",
                        "path": html_vid_path,
                        "url": response.url
                    })

            else:
                # Se tem vídeo e não é YouTube (ex.: SafeVideo), salvar HTML em ./output_with_videos/
                if has_video:
                    html_vid_path = self._save_html_to_output_with_videos(title, full_html)
                    
                    self.file_manifest.append({
                        "nome": sanitize_filename(title),
                        "tipo": "html_video_nondownloadable", 
                        "path": html_vid_path,
                        "url": response.url
                    })
            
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

    def _save_html_to_output_with_videos(self, title: str, full_html: str) -> str:
        """Salva HTML na pasta output_with_videos. Retorna o path completo."""
        os.makedirs("output_with_videos", exist_ok=True)
        html_vid_path = os.path.join("output_with_videos", sanitize_filename(title) + ".html")
        with open(html_vid_path, "w", encoding="utf-8") as f:
            f.write(full_html)
        self.logger.info("HTML salvo em output_with_videos (vídeo não baixado): %s", html_vid_path)
        return os.path.abspath(html_vid_path)


if __name__ == "__main__":
    process = CrawlerProcess()
    process.crawl(EduzzArticlesSpider)
    process.start()