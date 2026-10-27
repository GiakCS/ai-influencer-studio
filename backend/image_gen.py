"""Image generation helpers using Google Gemini Nano Banana via Emergent LLM key."""
import os
import base64
import random
import logging
from pathlib import Path
from dotenv import load_dotenv
from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent

load_dotenv(Path(__file__).parent / ".env")

logger = logging.getLogger(__name__)

EMERGENT_LLM_KEY = os.getenv("EMERGENT_LLM_KEY")
MODEL_ID = "gemini-3.1-flash-image-preview"

# 10 SFW influencer / fashion scenes used to build a photo batch
SCENES = [
    "seduta in un elegante caffè cittadino vicino a una grande vetrata, luce naturale del mattino, outfit casual chic",
    "in piedi su una terrazza panoramica al tramonto, skyline sullo sfondo, abito estivo elegante",
    "passeggiata per una via del centro storico europeo, moda street style, ora dorata",
    "ritratto in studio su fondale neutro, luce soft da beauty dish, look editoriale pulito",
    "in un giardino fiorito con bouquet in mano, atmosfera boho, luce diffusa primaverile",
    "seduta sul ponte di uno yacht di lusso, mare azzurro, copricostume estivo modesto, brezza tra i capelli",
    "in una hall di hotel di lusso con arredi dorati, abito raffinato da sera, illuminazione calda",
    "in un mercatino boho all'aperto tra tessuti colorati, look casual estivo, sorriso naturale",
    "su un belvedere di montagna con giacca alla moda, aria fresca, panorama sullo sfondo",
    "in un rooftop bar all'ora dorata con luci soffuse, outfit glamour elegante",
]

STYLE_SUFFIX = (
    "Foto ultra realistica, scatto professionale con reflex, alta risoluzione, "
    "pelle con dettaglio naturale, messa a fuoco nitida, estetica da influencer Instagram, "
    "contenuto SFW, elegante e di buon gusto."
)


def _identity_desc(c: dict) -> str:
    return (
        f"una modella influencer di nome {c.get('name')}, {c.get('age')} anni, "
        f"etnia/look {c.get('ethnicity')}, corporatura {c.get('body')}, "
        f"altezza {c.get('height')}, capelli {c.get('hair')}, occhi {c.get('eyes')}, "
        f"carnagione {c.get('skin')}, personalità {c.get('personality')}, "
        f"nicchia {c.get('niche')}, estetica {c.get('aesthetic')}"
    )


def build_cover_prompt(c: dict) -> str:
    return (
        f"Crea un ritratto fotografico a mezzo busto di {_identity_desc(c)}. "
        f"Sguardo verso la camera, sorriso naturale, sfondo elegante sfocato. "
        f"{STYLE_SUFFIX}"
    )


def build_scene_prompt(c: dict, scene: str) -> str:
    return (
        f"Usa esattamente lo stesso volto, la stessa identità e le stesse caratteristiche "
        f"della persona nell'immagine di riferimento (stessa modella). "
        f"Genera una nuova foto della stessa persona {scene}. "
        f"Mantieni coerenti viso, capelli ({c.get('hair')}), colore occhi ({c.get('eyes')}) "
        f"e corporatura ({c.get('body')}). Posa e inquadratura diverse. {STYLE_SUFFIX}"
    )


def _new_chat(session_id: str) -> LlmChat:
    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=session_id,
        system_message="Sei un generatore di immagini fotorealistiche di alta qualità per uno studio di AI influencer. Genera solo contenuti SFW.",
    )
    chat.with_model("gemini", MODEL_ID).with_params(modalities=["image", "text"])
    return chat


async def generate_cover(character: dict):
    """Generate a cover/reference portrait. Returns (base64, mime_type)."""
    chat = _new_chat(f"cover-{character.get('id')}")
    msg = UserMessage(text=build_cover_prompt(character))
    _, images = await chat.send_message_multimodal_response(msg)
    if images:
        return images[0]["data"], images[0].get("mime_type", "image/png")
    raise RuntimeError("Nessuna immagine generata per la cover")


async def generate_scene(character: dict, cover_b64: str, scene: str):
    """Generate a scene photo using the cover as identity reference. Returns (base64, mime_type)."""
    chat = _new_chat(f"scene-{character.get('id')}-{random.randint(1000,9999)}")
    msg = UserMessage(
        text=build_scene_prompt(character, scene),
        file_contents=[ImageContent(cover_b64)],
    )
    _, images = await chat.send_message_multimodal_response(msg)
    if images:
        return images[0]["data"], images[0].get("mime_type", "image/png")
    raise RuntimeError("Nessuna immagine generata per la scena")


def batch_scenes(n: int = 10) -> list:
    """Return n scene prompts (shuffled, with slight variation per batch)."""
    scenes = SCENES.copy()
    random.shuffle(scenes)
    return scenes[:n]


def theme_scenes(theme: str, n: int) -> list:
    """Build distinct photo directions from a free-form Italian theme."""
    clean_theme = " ".join(theme.strip().split())
    directions = [
        "ritratto editoriale ravvicinato",
        "inquadratura ambientata a figura intera",
        "scatto spontaneo in movimento",
        "composizione lifestyle con luce naturale",
        "inquadratura cinematografica con profondità di campo",
    ]
    random.shuffle(directions)
    return [
        f"seguendo questo tema espresso dall'utente: «{clean_theme}». "
        f"Interpretalo visivamente in modo fedele e concreto come {directions[index]}"
        for index in range(n)
    ]
