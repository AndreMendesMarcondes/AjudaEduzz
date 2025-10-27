"""
Eduzz Help Center scraper that:
- Crawls starting URLs and follows any link containing '/articles/'
- Extracts article title + content, generates PDFs and HTML copies
- Detects video content (YouTube only) and downloads the video
- Generates a JSON index list with each stored file (PDF + MP4)

JSON structure saved to: output_index.json
[ { "name": ..., "url": ..., "path": ..., "type": "pdf|mp4" }, ... ]
"""

import os
import re
import time
import json
from urllib.parse import urljoin

import scrapy
from scrapy.crawler import CrawlerProcess
from bs4 import BeautifulSoup
import yt_dlp  # for YouTube downloads


# Data collector for JSON
ITEM_INDEX = []


# Optional PDF backends
PDF_BACKENDS = {"pdfkit": None, "weasyprint": None}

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
    "https://ajuda.eduzz.com/hc/pt-br/articles/4403015162139-o-que-%C3%A9-um-infoproduto-e-como-cadastrar-myeduzz",
]



def sanitize_filename(name: str, maxlen: int = 180) -> str:
    name = re.sub(r"\s+", " ", name).strip()
    name = re.sub(r"[\\/:*?\"<>|]", "_", name)
    name = re.sub(r"_+", "_", name)
    return name[:maxlen].rstrip() or "arquivo"



class EduzzArticlesSpider(scrapy.Spider):
    name = "eduzz_articles"
    allowed_domains = ["ajuda.eduzz.com"]
    start_urls = START_URLS

    custom_settings = {
        "DOWNLOAD_DELAY": 0.3,
        "AUTOTHROTTLE_ENABLED": True,
        "USER_AGENT": "Mozilla/5.0",
        "LOG_LEVEL": "INFO",
        "RETRY_TIMES": 3,
    }

    def parse(self, response: scrapy.http.Response):
        page_url = response.url

        if "/articles/" in page_url:
            yield from self.parse_article(response)

        for href in response.css('a::attr(href)').getall():
            href = urljoin(response.url, href)
            if href.startswith("https://ajuda.eduzz.com") and ("/articles/" in href or "/hc/" in href):
                yield scrapy.Request(href, callback=self.parse)

    def parse_article(self, response: scrapy.http.Response):
        title, content_html = self._extract_title_body(response)
        if not title or not content_html:
            return

        full_html = f"""
        <!doctype html>
        <html lang="pt-BR">
        <head><meta charset="utf-8"></head>
        <body><h1>{self._escape_html(title)}</h1>{content_html}</body>
        </html>
        """

        soup = BeautifulSoup(content_html, "html.parser")
        has_video, youtube_src = self._detect_video(soup)

        fname = sanitize_filename(title)

        # HTML copies
        if has_video:
            os.makedirs("output_with_videos", exist_ok=True)
            html_path = os.path.join("output_with_videos", f"{fname}.html")
        else:
            os.makedirs("output_html", exist_ok=True)
            html_path = os.path.join("output_html", f"{fname}.html")

        with open(html_path, "w", encoding="utf-8") as f:
            f.write(full_html)

        if has_video:
            self.logger.info(f"HTML com vídeo salvo: {html_path}")
        else:
            self.logger.info(f"HTML salvo: {html_path}")

        # YouTube download if detected
        # -------- Tratamento de vídeos --------
        if youtube_src:
            try:
                video_url = self._normalize_youtube_url(youtube_src)
                self.logger.info(f"🎯 Tentando baixar YouTube: {video_url}")

                os.makedirs("videos_downloaded", exist_ok=True)
                outtmpl = os.path.join("videos_downloaded", f"{fname} - %(title)s.%(ext)s")

                ydl_opts = {
                    "format": "bestvideo+bestaudio/best",
                    "merge_output_format": "mp4",
                    "outtmpl": outtmpl,
                    "noplaylist": True,
                    "quiet": True,
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([video_url])

                # Detectar arquivo baixado
                saved = next(
                    (p for p in os.listdir("videos_downloaded") if p.startswith(fname) and p.endswith(".mp4")),
                    None,
                )
                if saved:
                    fullp = os.path.abspath(os.path.join("videos_downloaded", saved))
                    ITEM_INDEX.append({
                        "name": saved,
                        "url": response.url,
                        "path": fullp,
                        "type": "mp4",
                        "downloaded": True,
                    })
                    self.logger.info(f"✅ Vídeo YouTube baixado: {saved}")
                else:
                    raise Exception("yt-dlp não retornou arquivo")

            except Exception as e:
                self.logger.error(f"Erro no vídeo YouTube: {e}")
                # Se falhar no download → entra como "não baixado"
                os.makedirs("videos_not_downloaded", exist_ok=True)
                fail_name = fname + "_youtube_failed.mp4"
                fail_path = os.path.abspath(os.path.join("videos_not_downloaded", fail_name))
                ITEM_INDEX.append({
                    "name": fail_name,
                    "url": response.url,
                    "path": fail_path,
                    "type": "mp4",
                    "downloaded": False,
                })
        else:
            # Quando tem vídeo mas não é YouTube → SafeVideo
            if has_video:
                os.makedirs("videos_not_downloaded", exist_ok=True)
                fail_name = fname + "_safevideo.m3u8"
                fail_path = os.path.abspath(os.path.join("videos_not_downloaded", fail_name))
                ITEM_INDEX.append({
                    "name": fail_name,
                    "url": response.url,
                    "path": fail_path,
                    "type": "mp4",
                    "downloaded": False,
                })
                self.logger.info(f"⚠️ SafeVideo detectado, não baixado: {fail_name}")


        # Save PDF
        pdf_path = self._save_pdf(title, full_html)
        if pdf_path:
            ITEM_INDEX.append({
                "name": os.path.basename(pdf_path),
                "url": response.url,
                "path": os.path.abspath(pdf_path),
                "type": "pdf",
            })
            self.logger.info(f"📄 PDF catalogado: {pdf_path}")

    @staticmethod
    def _escape_html(t: str) -> str:
        return (t.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;"))

    @staticmethod
    def _detect_video(soup: BeautifulSoup):
        youtube = None
        has_video = False
        for iframe in soup.find_all("iframe"):
            src = iframe.get("src", "")
            if "youtube" in src or "youtu.be" in src:
                return True, src
            if "video" in src or "player" in src:
                has_video = True
        if soup.find("video"):
            has_video = True
        return has_video, youtube

    @staticmethod
    def _normalize_youtube_url(src: str) -> str:
        if "embed/" in src:
            vid = src.split("embed/")[1].split("?")[0]
            return f"https://youtu.be/{vid}"
        return src

    def _extract_title_body(self, response):
        title = response.css("h1.article-title::text").get()
        if title:
            title = title.strip()
        body = response.css("div.article-body").get()
        return title, body

    def _save_pdf(self, title, html):
        os.makedirs("output_pdfs", exist_ok=True)
        fname = sanitize_filename(title) + ".pdf"
        path = os.path.join("output_pdfs", fname)
        try:
            if PDF_BACKENDS["pdfkit"]:
                PDF_BACKENDS["pdfkit"].from_string(html, path)
            else:
                raise Exception("pdfkit not working")
            return path
        except:
            try:
                PDF_BACKENDS["weasyprint"](string=html).write_pdf(path)
                return path
            except:
                fail = os.path.join("output_pdfs", fname.replace(".pdf", ".html"))
                with open(fail, "w", encoding="utf-8") as f:
                    f.write(html)
                return fail



if __name__ == "__main__":
    process = CrawlerProcess()
    process.crawl(EduzzArticlesSpider)
    process.start()

    # Save final JSON
    with open("output_index.json", "w", encoding="utf-8") as f:
        json.dump(ITEM_INDEX, f, ensure_ascii=False, indent=2)

    print("\n🎉 FINISHED! Index JSON gerado em: output_index.json")
