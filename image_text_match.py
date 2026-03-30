from PIL import Image
import torch
from transformers import CLIPProcessor, CLIPModel

# Load once (global)
model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")

def image_text_similarity(image_path: str, text: str) -> float:
    image = Image.open(image_path).convert("RGB")

    inputs = processor(
        text=[text],
        images=image,
        return_tensors="pt",
        padding=True
    )

    outputs = model(**inputs)

    # ✅ Normalize embeddings
    image_embeds = outputs.image_embeds / outputs.image_embeds.norm(dim=-1, keepdim=True)
    text_embeds = outputs.text_embeds / outputs.text_embeds.norm(dim=-1, keepdim=True)

    # ✅ Cosine similarity
    similarity = (image_embeds @ text_embeds.T).item()

    return similarity