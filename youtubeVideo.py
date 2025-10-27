import os
import requests
from bs4 import BeautifulSoup
import yt_dlp

URL = "https://ajuda.eduzz.com/hc/pt-br/articles/18570212118811-como-alterar-a-logo-da-minha-p%C3%A1gina"

# Cria a pasta "videos" se ela não existir
os.makedirs("videos", exist_ok=True)

response = requests.get(URL)
response.raise_for_status()

soup = BeautifulSoup(response.text, "html.parser")

iframe = soup.find("iframe", src=lambda x: x and "youtube" in x)

if iframe:
    embed_url = iframe["src"]

    if "embed/" in embed_url:
        video_id = embed_url.split("embed/")[1].split("?")[0]
        video_url = f"https://youtu.be/{video_id}"
    else:
        video_url = embed_url

    print(f"Vídeo encontrado: {video_url}")

    ydl_opts = {
        "format": "bestvideo+bestaudio/best",
        "merge_output_format": "mp4",
        "outtmpl": "videos/%(title)s.%(ext)s"  # Salvar na pastinha videos
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([video_url])

    print("Download concluído com classe e organização ✅🗂️")
else:
    print("Nenhum vídeo encontrado")
