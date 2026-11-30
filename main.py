import os
import json
import asyncio
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

def generate_content():
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = """
    You are an expert YouTube scriptwriter using the 'youtube-agent-skill' framework.
    Write a 40-second viral YouTube Short script about a mind-blowing Future Tech or AI discovery for a US audience.
    
    RULES:
    - HOOK (Scene 1): Contrarian truth or shocking AI fact (max 10 words).
    - RETENTION: Short, punchy American English sentences (8-12 words each).
    - TITLE: High-CTR title under 55 chars without repeating Scene 1 words.
    
    Return ONLY valid JSON without markdown blocks:
    {
      "title": "High-CTR Title #Shorts",
      "description": "Curiosity-driven description #AI #FutureTech #Shorts",
      "scenes": [
        {"text": "Shocking hook line here.", "image_prompt": "cinematic futuristic AI neon vertical 9:16 8k"},
        {"text": "Surprising data or fact here.", "image_prompt": "glowing humanoid robot dark background vertical 9:16 8k"},
        {"text": "How this changes daily life.", "image_prompt": "futuristic smart city night data streams vertical 9:16 8k"},
        {"text": "Mind-bending closing question.", "image_prompt": "digital human brain glowing blue circuit vertical 9:16 8k"}
      ]
    }
    """
    response = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    clean_json = response.text.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(clean_json)

async def create_voice(text, filename):
    communicate = edge_tts.Communicate(text, "en-US-AndrewNeural")
    await communicate.save(filename)

def create_captioned_image(prompt, caption_text, filename):
    url = f"https://pollinations.ai{requests.utils.quote(prompt)}?width=1080&height=1920&nologo=true"
    img_data = requests.get(url, timeout=60).content
    with open("temp.jpg", "wb") as f:
        f.write(img_data)

    img = Image.open("temp.jpg").convert("RGB").resize((1080, 1920))
    draw = ImageDraw.Draw(img)
    
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 65)
    except:
        font = ImageFont.load_default()

    words = caption_text.upper().split()
    lines, current_line = [], []
    for word in words:
        if len(" ".join(current_line + [word])) <= 22:
            current_line.append(word)
        else:
            lines.append(" ".join(current_line))
            current_line = [word]
    if current_line:
        lines.append(" ".join(current_line))

    y_text = 1250
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        text_width = bbox[2] - bbox[0]
        x_text = (1080 - text_width) / 2
        for dx, dy in [(-4,-4), (4,-4), (-4,4), (4,4)]:
            draw.text((x_text+dx, y_text+dy), line, font=font, fill="black")
        draw.text((x_text, y_text), line, font=font, fill="#FFD700")
        y_text += 85

    img.save(filename)

def build_video(data):
    clips = []
    for idx, scene in enumerate(data["scenes"]):
        audio_file = f"audio_{idx}.mp3"
        img_file = f"img_{idx}.jpg"
        
        asyncio.run(create_voice(scene["text"], audio_file))
        create_captioned_image(scene["image_prompt"], scene["text"], img_file)
        
        audio_clip = AudioFileClip(audio_file)
        img_clip = ImageClip(img_file).set_duration(audio_clip.duration).set_audio(audio_clip)
        clips.append(img_clip)
        
    final_video = concatenate_videoclips(clips, method="compose")
    
    try:
        bg_url = "https://pixabay.com"
        with open("bg.mp3", "wb") as f:
            f.write(requests.get(bg_url, timeout=30).content)
        bg_music = AudioFileClip("bg.mp3").volumex(0.12).set_duration(final_video.duration)
        final_audio = CompositeAudioClip([final_video.audio, bg_music])
        final_video = final_video.set_audio(final_audio)
    except:
        pass

    final_video.write_videofile("output.mp4", fps=24, codec="libx264", audio_codec="aac")

def upload_to_youtube(title, description):
    creds = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://googleapis.com",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"]
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": ["AI", "FutureTech", "Technology", "Shorts"],
            "categoryId": "28"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload("output.mp4", chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    print("Uploaded Video ID:", response["id"])

if __name__ == "__main__":
    content = generate_content()
    build_video(content)
    upload_to_youtube(content["title"], content["description"])
