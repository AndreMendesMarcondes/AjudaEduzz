"""
Eduzz Help Center scraper that:
- Crawls starting URLs and follows any link containing '/articles/'
- Extracts the article title and body content
- Saves one PDF per article with the title as the filename
- Also saves the HTML of each article in:
    - output_with_videos/ if the page has a video (iframe/video)
    - output_html/ if the page has no video
- If the page has a YouTube iframe, attempts to download the video with yt-dlp
  and saves it in output_with_videos/ (prefixed by the article title).

Usage (create a fresh venv is recommended):

pip install scrapy pdfkit weasyprint beautifulsoup4 yt-dlp
# For high-fidelity PDFs with pdfkit you ALSO need wkhtmltopdf installed on your OS:
#   Windows/macOS: download from https://wkhtmltopdf.org/downloads.html and install
#   Linux (Debian/Ubuntu): sudo apt-get install -y wkhtmltopdf
# If wkhtmltopdf is missing, the code falls back to WeasyPrint if available.

Run:
    python eduzz_help_center_spider.py

Output:
    PDFs:           ./output_pdfs/<sanitized-title>.pdf  (or .html fallback)
    HTML (no video):./output_html/<sanitized-title>.html
    HTML (with video):./output_with_videos/<sanitized-title>.html
    YouTube video (if any): ./output_with_videos/<sanitized-title> - <yt-title>.<ext>

Notes:
- The scraper is tailored for Zendesk Guide pages (ajuda.eduzz.com). It looks for
  common selectors like 'h1.article-title' and '.article-body'. If the DOM changes,
  adjust the CSS/XPath selectors in `_extract_title_body`.
- Respects Scrapy politeness (DOWNLOAD_DELAY) and only crawls ajuda.eduzz.com.
"""

import os
import re
import time
from urllib.parse import urljoin

import scrapy
from scrapy.crawler import CrawlerProcess
from bs4 import BeautifulSoup
import yt_dlp  # NEW: for YouTube downloads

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
    PDF_BACKENDS["weasyprint"] = HTML
except Exception:
    pass


START_URLS = [
    "https://ajuda.eduzz.com/hc/pt-br/articles/37876032184987-como-adicionar-legendas-no-safevideo",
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

    def parse(self, response: scrapy.http.Response):
        page_url = response.url

        # 1) If this is an article, parse it
        if "/articles/" in page_url:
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

        # -------- Detectar vídeos e tratar duplicação de HTML --------
        soup = BeautifulSoup(content_html, "html.parser")
        has_video, youtube_src = self._detect_video(soup)

        # Salvar HTML na pasta normal conforme regra:
        # - Com vídeo: duplicar em output_with_videos
        # - Sem vídeo: ir para output_html
        if has_video:
            os.makedirs("output_with_videos", exist_ok=True)
            html_vid_path = os.path.join("output_with_videos", sanitize_filename(title) + ".html")
            with open(html_vid_path, "w", encoding="utf-8") as f:
                f.write(full_html)
            self.logger.info("Cópia HTML (com vídeo) salva: %s", html_vid_path)
        else:
            os.makedirs("output_html", exist_ok=True)
            html_norm_path = os.path.join("output_html", sanitize_filename(title) + ".html")
            with open(html_norm_path, "w", encoding="utf-8") as f:
                f.write(full_html)
            self.logger.info("HTML (sem vídeo) salvo: %s", html_norm_path)

        # -------- Se for YouTube: tentar baixar com yt-dlp --------
        if youtube_src:
            try:
                video_url = self._normalize_youtube_url(youtube_src)
                self.logger.info("Baixando vídeo do YouTube: %s", video_url)

                # salvar o vídeo junto da pasta de páginas com vídeo
                os.makedirs("output_with_videos", exist_ok=True)
                outtmpl = os.path.join("output_with_videos", f"{sanitize_filename(title)} - %(title)s.%(ext)s")

                ydl_opts = {
                    "format": "bestvideo+bestaudio/best",
                    "merge_output_format": "mp4",
                    "outtmpl": outtmpl,
                    "noplaylist": True,
                    "quiet": True,
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([video_url])

                self.logger.info("✅ Vídeo YouTube baixado com sucesso.")
            except Exception as e:
                self.logger.error("Erro ao baixar vídeo do YouTube: %s", e)

        # -------- Salvar PDF (como já fazia antes) --------
        self._save_pdf(title, full_html)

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

    @staticmethod
    def _normalize_youtube_url(src: str) -> str:
        """Converte um src de iframe em URL válida de vídeo YouTube."""
        if "embed/" in src:
            video_id = src.split("embed/")[1].split("?")[0]
            return f"https://youtu.be/{video_id}"
        return src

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

    def _save_pdf(self, title: str, html: str):
        os.makedirs("output_pdfs", exist_ok=True)
        filename = sanitize_filename(title) + ".pdf"
        path = os.path.join("output_pdfs", filename)

        # Try pdfkit first (best fidelity if wkhtmltopdf is installed)
        if PDF_BACKENDS["pdfkit"] is not None:
            try:
                config = None
                wkhtml = os.environ.get("WKHTMLTOPDF")
                if wkhtml:
                    config = PDF_BACKENDS["pdfkit"].configuration(wkhtmltopdf=wkhtml)
                PDF_BACKENDS["pdfkit"].from_string(html, path, configuration=config)
                self.logger.info("PDF salvo (pdfkit): %s", path)
                return
            except Exception as e:
                self.logger.warning("pdfkit falhou, tentando WeasyPrint. Erro: %s", e)

        # Fallback to WeasyPrint
        if PDF_BACKENDS["weasyprint"] is not None:
            try:
                PDF_BACKENDS["weasyprint"](string=html).write_pdf(path)
                self.logger.info("PDF salvo (WeasyPrint): %s", path)
                return
            except Exception as e:
                self.logger.error("WeasyPrint falhou: %s", e)

        # Last resort: save as .html so nothing is lost
        html_path = os.path.join("output_pdfs", sanitize_filename(title) + ".html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)
        self.logger.error(
            "Nenhum backend de PDF disponível/funcional. Salvei HTML em: %s",
            html_path,
        )


if __name__ == "__main__":
    process = CrawlerProcess()
    process.crawl(EduzzArticlesSpider)
    process.start()
