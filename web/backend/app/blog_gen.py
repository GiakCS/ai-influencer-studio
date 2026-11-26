"""Bozze del blog: scena di vita quotidiana + foto (Gemini image) + didascalia (Gemini text).

La foto riusa `image_gen.generate_scene`, che passa la cover del personaggio come
riferimento di identità: così il volto resta coerente tra un post e l'altro.
"""
import logging
import random

from . import image_gen
from .config import settings

logger = logging.getLogger(__name__)

# Scene ricavate dai post pubblicati sul blog originale (vita da studentessa a Roma)
DAILY_SCENES = [
    "standing in line at a local bakery holding a cornetto, dressed in a casual chic outfit",
    "studying Italian grammar flashcards at a sunny kitchen table next to a vase of tulips",
    "repotting a small lemon tree in terracotta pots on a sunlit windowsill",
    "walking her bike through a quiet alley with fresh flowers in the front basket",
    "wearing a new scarf and sunglasses while walking across a cobblestone piazza",
    "folding freshly thrifted clothes into a vintage suitcase in her bedroom",
    "watering a row of potted basil and mint on her tiny Roman balcony in the early morning light",
    "browsing silk blouses and old buttons at a vintage market stall in Trastevere",
    "trying on vintage denim in a tiny dressing room of a Roman thrift shop",
    "arranging wildflowers in a mismatched vase on her bedroom desk",
    "choosing earrings in front of a mirror before going out for the evening",
    "wandering through the Roman botanical garden taking photos of unusual plants",
    "sipping a cappuccino at a small outdoor café table on a narrow street",
    "reading a paperback on the steps of a fountain in the late afternoon",
    "buying fresh tomatoes and peaches at the Campo de' Fiori market",
    "sketching in a notebook on a bench in Villa Borghese park",
    "carrying a bag of groceries up a narrow stone staircase to her apartment",
    "eating gelato on a bridge over the Tiber at golden hour",
    "planting seeds in small pots on a terrace with terracotta rooftops behind her",
    "looking through old records at a flea market at Porta Portese",
]

CAPTION_PROMPT = (
    "You write Instagram-style captions for {name}, a {age}-year-old American exchange student "
    "living in Rome who loves gardening and vintage fashion. Write ONE caption in English, first "
    "person, warm and gentle, 1-2 sentences, at most 220 characters, optionally ending with one "
    "emoji. No hashtags, no quotes. The photo shows her {scene}."
)


def pick_scenes(n: int, recent: list[str] | None = None, rng: random.Random | None = None) -> list[str]:
    """n scene diverse, evitando quelle usate di recente finché possibile."""
    rng = rng or random.Random()
    recent_set = set(recent or [])
    fresh = [s for s in DAILY_SCENES if s not in recent_set]
    pool = fresh if len(fresh) >= n else DAILY_SCENES
    return image_gen._sample_cycle(rng, pool, n)


def fallback_caption(scene: str) -> str:
    return f"A little moment from today: {scene}. Rome keeps surprising me 🌿"


async def generate_caption(character: dict, scene: str) -> str:
    """Didascalia con Gemini text; se fallisce si usa un testo di riserva (modificabile in admin)."""
    prompt = CAPTION_PROMPT.format(name=character.get("name", "Camilla"), age=character.get("age", 19), scene=scene)
    try:
        client = image_gen._gemini()
        response = await client.aio.models.generate_content(model=settings.gemini_text_model, contents=prompt)
        text = (getattr(response, "text", "") or "").strip().strip('"').strip()
        if text:
            return text[:400]
    except Exception as exc:
        logger.warning("Didascalia non generata, uso il testo di riserva: %s", exc)
    return fallback_caption(scene)


def build_photo_scene(scene: str) -> str:
    """Prompt completo per la foto: scena + regole 'foto da smartphone' già definite in image_gen."""
    rng = random.Random()
    return image_gen._scene(
        rng.choice(image_gen.SHOT_TYPES),
        f"Rome, Italy — {scene}",
        rng.choice(image_gen.LIGHTING),
        rng.choice(image_gen.EXPRESSIONS),
        rng.sample(image_gen.IMPERFECTIONS, 2),
    )
