"""Smartphone-style photo generation with Google Gemini (direct API, no middleman).

The prompts aim for photos that look taken with a phone by the woman herself (or by
a friend), not a professional shoot. Each photo in a batch gets a different mix of
shot type, place, light, expression and small imperfections.
"""
import asyncio
import base64
import io
import logging
import random

from .config import settings

logger = logging.getLogger(__name__)

GENERATION_ATTEMPTS = 3
JPEG_QUALITY = 90
ASPECT_RATIO = "3:4"


class ImageGenerationError(Exception):
    pass


# How the photo was taken. Each entry describes the camera, the framing and the pose.
SHOT_TYPES = [
    "front-camera selfie at arm's length, phone held slightly above eye level, her arm partly "
    "visible at the edge of the frame, face fills the upper part of the picture",
    "mirror selfie, phone held at chest height so the whole face stays visible, phone and hand "
    "reflected in the mirror, outfit visible from head to knees",
    "0.5x ultra-wide front-camera selfie taken from slightly above, mild wide-angle distortion "
    "at the edges, more of the surroundings visible",
    "candid photo taken by a friend with the rear camera from about two metres away, she is "
    "mid-laugh and not looking at the lens",
    "photo taken with the phone propped on a table using the self-timer, full body, slightly "
    "low angle, she has just finished walking into position",
    "night photo taken by a friend with the direct phone flash on, harsh frontal flash light, "
    "bright skin highlights, dark background, slight red tint in the shadows",
    "selfie in the driver's seat of a parked car, seatbelt on, soft light from the side window, "
    "seat headrest and car interior visible",
    "golden-hour selfie facing the sun, warm lens flare, highlights slightly blown out, squinting a little",
    "close-up selfie in a bathroom mirror while getting ready, small items on the sink, "
    "warm vanity light from above",
    "photo taken by a friend sitting across the table, slightly tilted framing, drinks and "
    "plates in the foreground, she looks into the lens",
    "elevator mirror outfit check, phone held off to the side so the face stays fully visible, "
    "fluorescent elevator light",
    "iPhone portrait-mode photo taken by a friend, background blur with the slightly imperfect "
    "edges typical of computational bokeh around the hair",
    "spontaneous selfie while walking, slight motion blur on the background, hair moved by the wind",
    "front-camera selfie lying on a bed or sofa, phone held above her face, relaxed, soft indoor light",
]

# Where the photo is taken (used when the user does not give a theme).
SETTINGS = [
    "a small neighbourhood café, by the window, cappuccino on the table",
    "a city street in the centre of an Italian town, shops and scooters in the background",
    "a beach in the late afternoon, towel and bag on the sand",
    "her apartment living room, plants, a messy throw blanket, natural window light",
    "a rooftop terrace at sunset, city skyline behind her",
    "a supermarket aisle, holding a basket, ordinary fluorescent light",
    "a hotel room with an unmade bed, late morning light through curtains",
    "a gym, mirrors and equipment, wearing sportswear",
    "a park on a sunny day, sitting on the grass",
    "a train seat by the window, landscape passing outside",
    "a restaurant at dinner, warm dim light, wine glasses on the table",
    "a friend's house party, string lights, people blurred in the background",
    "a mountain viewpoint, light jacket, windy weather",
    "a boat deck on a summer day, sea and coastline behind her",
    "a clothing store fitting room, trying on an outfit",
    "a balcony in the morning with a coffee mug, pyjamas and a cardigan",
]

LIGHTING = [
    "soft overcast daylight",
    "bright midday sun with hard shadows",
    "warm golden-hour light",
    "cool blue-hour light after sunset",
    "mixed indoor light: window daylight plus warm lamps",
    "plain indoor ceiling light",
]

EXPRESSIONS = [
    "relaxed natural smile",
    "laughing with eyes slightly closed",
    "neutral expression, lips relaxed",
    "playful look, slight head tilt",
    "soft smile with closed lips",
    "surprised half-laugh, caught off guard",
    "confident look straight into the lens",
    "thoughtful look slightly away from the camera",
]

IMPERFECTIONS = [
    "horizon slightly tilted",
    "a strand of hair falling across her face",
    "subject a little off-centre",
    "small everyday clutter in the frame",
    "slightly overexposed highlights",
    "light digital noise in the shadows",
    "a faint haze from a smudged lens",
    "part of an object cropped awkwardly at the edge of the frame",
    "slight motion blur on one hand",
    "visible flyaway hairs",
]

# "sexy" style: same smartphone realism, but alluring and flirtatious. Never nudity or explicit content.
STYLES = ("standard", "sexy")

SEXY_SHOT_TYPES = [
    "mirror selfie, body slightly turned with one hip pushed out, phone at chest height so the face "
    "stays visible, outfit visible from head to thighs",
    "front-camera selfie lying on her side on a bed, phone held above, hair spread on the pillow, "
    "warm bedside lamp light",
    "photo taken by a friend from slightly below, she leans against a wall with one knee bent, "
    "looking down into the lens over her shoulder",
    "close-up selfie with the phone slightly above, chin lowered, eyes looking up into the lens",
    "candid photo by the pool taken by a friend, she sits on the edge with legs in the water, "
    "leaning back on her hands",
    "self-timer photo sitting on the edge of a bed, legs crossed, leaning slightly forward toward the camera",
    "night photo with the direct phone flash, she is at a party leaning toward the camera, "
    "dark background, glossy highlights on the skin",
    "golden-hour photo on a balcony taken by a friend, she looks back over her shoulder, warm backlight in her hair",
]

SEXY_EXPRESSIONS = [
    "seductive half-smile, eyes locked on the lens",
    "biting her lower lip slightly, intense gaze",
    "flirtatious look over her shoulder",
    "lips slightly parted, sultry eyes",
    "teasing smile, one eyebrow slightly raised",
    "confident inviting gaze, chin slightly lowered",
]

SEXY_RULES = (
    "Mood: sensual, alluring and flirtatious, like a confident woman who wants to catch the viewer's "
    "attention and invite him closer. Seduction comes from the gaze, the expression, the body language "
    "and the pose: hand running through her hair, arched back, hip pushed out, leaning toward the camera. "
    "Outfit (unless the theme says otherwise): form-fitting and revealing but covering, for example "
    "a bodycon mini dress, a low-cut top, a bikini, a satin slip dress or opaque lace lingerie. "
    "Glossy lips and slightly more makeup than everyday. "
    "Strict limits: no nudity, no exposed nipples or genitals, no see-through fabric, no sexual acts, "
    "nothing sexually explicit."
)

REALISM_RULES = (
    "The result must look like a real, unedited photo posted on Instagram, shot on a recent iPhone. "
    "Smartphone camera traits: wide-angle lens (about 24 mm, front camera about 23 mm), deep depth of "
    "field with the background mostly in focus (unless portrait mode is requested), computational HDR, "
    "light sharpening and JPEG compression. Real skin texture with pores, fine hairs, small blemishes "
    "and natural shine, light everyday makeup. Casual, unplanned composition. Vertical 3:4 framing. "
    "Avoid: studio lighting, professional retouching, DSLR bokeh, cinematic colour grading, fashion "
    "editorial poses, plastic or airbrushed skin, perfect symmetry, CGI or 3D-render look, "
    "illustration, oversaturated colours, text, watermarks, logos. "
)
STANDARD_RULES = "Safe-for-work, tasteful content only; the person is an adult."
SEXY_LIMITS = "The person is an adult. No nudity, nothing sexually explicit."

SYSTEM_MESSAGE = (
    "You generate photorealistic smartphone-style photos of an adult virtual influencer. "
    "Keep the same person's identity across photos. Never generate nudity or sexually explicit content."
)


def _style_rules(style: str) -> str:
    return f"{SEXY_RULES} {SEXY_LIMITS}" if style == "sexy" else STANDARD_RULES


def _identity_desc(c: dict) -> str:
    return (
        f"an adult woman, {c.get('age')} years old, {c.get('ethnicity')} look, "
        f"{c.get('body')} build, height {c.get('height')}, hair: {c.get('hair')}, "
        f"eyes: {c.get('eyes')}, skin: {c.get('skin')}. "
        f"Personality: {c.get('personality')}. Content niche: {c.get('niche')}. "
        f"Personal style: {c.get('aesthetic')}"
    )


def build_cover_prompt(c: dict) -> str:
    """The cover is the identity reference for every later photo: clear, frontal, well lit."""
    return (
        f"Create a casual front-camera selfie of {_identity_desc(c)}. "
        "She is at home near a window in soft daylight, phone at arm's length at eye level, "
        "looking straight into the lens with a relaxed natural smile. Face fully visible and "
        "unobstructed, head and shoulders in frame, simple everyday top. "
        f"{REALISM_RULES}{STANDARD_RULES}"
    )


def build_scene_prompt(c: dict, scene: str, style: str = "standard") -> str:
    return (
        "The attached image is ONLY a reference for the person's identity: face shape, facial "
        "features, eye colour, skin tone and hair. Generate a completely new photo of that same "
        "woman. Do NOT copy the pose, framing, outfit, background, lighting or expression of the "
        "reference image. "
        f"Keep her consistent: hair {c.get('hair')}, eyes {c.get('eyes')}, build {c.get('body')}, "
        f"style {c.get('aesthetic')}. "
        f"New photo: {scene}. "
        f"{REALISM_RULES}{_style_rules(style)}"
    )


def _scene(shot: str, place: str, light: str, expression: str, flaws: list) -> str:
    return (
        f"{shot}. Location: {place}. Light: {light}. Expression: {expression}. "
        f"Natural imperfections: {', '.join(flaws)}"
    )


def _sample_cycle(rng: random.Random, pool: list, n: int) -> list:
    """Pick n items with no repeats until the pool is exhausted."""
    picked = []
    while len(picked) < n:
        chunk = pool.copy()
        rng.shuffle(chunk)
        picked.extend(chunk)
    return picked[:n]


def _pools(style: str) -> tuple[list, list]:
    if style == "sexy":
        return SEXY_SHOT_TYPES, SEXY_EXPRESSIONS
    return SHOT_TYPES, EXPRESSIONS


def batch_scenes(n: int = 10, rng: random.Random | None = None, style: str = "standard") -> list:
    """Return n distinct scene descriptions mixing shot type, place, light and mood."""
    rng = rng or random.Random()
    shot_pool, expression_pool = _pools(style)
    shots = _sample_cycle(rng, shot_pool, n)
    places = _sample_cycle(rng, SETTINGS, n)
    lights = _sample_cycle(rng, LIGHTING, n)
    expressions = _sample_cycle(rng, expression_pool, n)
    return [
        _scene(shots[i], places[i], lights[i], expressions[i], rng.sample(IMPERFECTIONS, 2))
        for i in range(n)
    ]


def theme_scenes(theme: str, n: int, rng: random.Random | None = None, style: str = "standard") -> list:
    """Build distinct smartphone shots from a free-form Italian theme.

    The theme decides place, outfit and mood; each shot varies camera, framing,
    light and expression so the photos of a batch do not look alike.
    """
    rng = rng or random.Random()
    clean_theme = " ".join(theme.strip().split())
    shot_pool, expression_pool = _pools(style)
    shots = _sample_cycle(rng, shot_pool, n)
    lights = _sample_cycle(rng, LIGHTING, n)
    expressions = _sample_cycle(rng, expression_pool, n)
    place = (
        f"follow this theme written by the user in Italian, interpreting it faithfully and concretely "
        f"(place, outfit, activity): «{clean_theme}»"
    )
    return [
        _scene(shots[i], place, lights[i], expressions[i], rng.sample(IMPERFECTIONS, 2))
        for i in range(n)
    ]


def to_jpeg(data: bytes) -> bytes:
    """Re-encode the model output as JPEG, like a phone photo. Falls back to the original."""
    try:
        from PIL import Image

        image = Image.open(io.BytesIO(data)).convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return buffer.getvalue()
    except Exception as exc:  # keep the original image rather than losing it
        logger.warning("Conversione JPEG non riuscita: %s", exc)
        return data


_client = None


def _gemini():
    global _client
    if not settings.gemini_api_key:
        raise ImageGenerationError("Chiave GEMINI_API_KEY non configurata sul server")
    if _client is None:
        from google import genai

        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def _first_image(response) -> bytes | None:
    for candidate in getattr(response, "candidates", None) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            if inline is not None and getattr(inline, "data", None):
                data = inline.data
                return base64.b64decode(data) if isinstance(data, str) else data
    return None


async def _generate(text: str, reference_jpeg: bytes | None = None) -> bytes:
    """Send one prompt, retrying when the model fails or answers without an image."""
    from google.genai import types

    client = _gemini()
    contents = [text]
    if reference_jpeg:
        contents.append(types.Part.from_bytes(data=reference_jpeg, mime_type="image/jpeg"))
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_MESSAGE,
        response_modalities=["IMAGE"],
        image_config=types.ImageConfig(aspect_ratio=ASPECT_RATIO),
    )
    last_error = None
    for attempt in range(1, GENERATION_ATTEMPTS + 1):
        try:
            response = await client.aio.models.generate_content(
                model=settings.gemini_image_model, contents=contents, config=config
            )
            data = _first_image(response)
            if data:
                return to_jpeg(data)
            last_error = ImageGenerationError("Il modello non ha restituito un'immagine")
        except Exception as exc:
            last_error = exc
        logger.warning("Tentativo %s/%s non riuscito: %s", attempt, GENERATION_ATTEMPTS, last_error)
        if attempt < GENERATION_ATTEMPTS:
            await asyncio.sleep(2 * attempt)
    raise ImageGenerationError("Nessuna immagine generata") from last_error


async def generate_cover(character: dict) -> bytes:
    """Cover/reference portrait as JPEG bytes."""
    return await _generate(build_cover_prompt(character))


async def generate_scene(character: dict, cover_jpeg: bytes, scene: str, style: str = "standard") -> bytes:
    """Scene photo (JPEG bytes) using the cover as identity reference."""
    return await _generate(build_scene_prompt(character, scene, style), cover_jpeg)
