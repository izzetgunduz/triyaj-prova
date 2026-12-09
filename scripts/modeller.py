"""Bu API anahtarıyla kullanılabilen Gemini 'flash' modellerini listeler."""
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client()  # Değişkende tutuyoruz ki liste okunurken kapanmasın

for model in client.models.list():
    if "flash" in model.name:
        print(model.name)