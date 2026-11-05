"""Prompt construction for smartphone-style photos."""
import io
import random
from app import image_gen

CHARACTER = {
    "id": "c1", "name": "Giulia", "age": 24, "ethnicity": "Italian", "body": "slim",
    "height": "168 cm", "hair": "long brown", "eyes": "green", "skin": "olive",
    "personality": "sunny", "niche": "travel", "aesthetic": "casual chic",
}


def test_batch_scenes_use_a_different_shot_type_for_each_photo():
    scenes = image_gen.batch_scenes(10, random.Random(1))
    shots = [next(s for s in image_gen.SHOT_TYPES if scene.startswith(s)) for scene in scenes]
    assert len(set(shots)) == 10
    assert len(set(scenes)) == 10


def test_batch_scenes_handle_more_photos_than_shot_types():
    scenes = image_gen.batch_scenes(len(image_gen.SHOT_TYPES) + 3, random.Random(2))
    assert len(scenes) == len(image_gen.SHOT_TYPES) + 3


def test_theme_scenes_keep_user_theme_and_vary_shots():
    scenes = image_gen.theme_scenes("  Weekend   a Capri, abito bianco ", 5, random.Random(3))
    assert all("«Weekend a Capri, abito bianco»" in s for s in scenes)
    assert len({s.split(".")[0] for s in scenes}) == 5


def test_prompts_ask_for_smartphone_look_and_adult_subject():
    cover = image_gen.build_cover_prompt(CHARACTER)
    scene = image_gen.build_scene_prompt(CHARACTER, image_gen.batch_scenes(1)[0])
    for prompt in (cover, scene):
        assert "iPhone" in prompt
        assert "adult" in prompt
        assert "reflex" not in prompt.lower()
    assert "Do NOT copy the pose" in scene


def test_sexy_style_uses_alluring_shots_but_forbids_nudity():
    scenes = image_gen.theme_scenes("Serata in discoteca", 3, random.Random(4), style="sexy")
    assert all(any(s.startswith(shot) for shot in image_gen.SEXY_SHOT_TYPES) for s in scenes)
    prompt = image_gen.build_scene_prompt(CHARACTER, scenes[0], "sexy")
    assert "flirtatious" in prompt and "no nudity" in prompt and "adult" in prompt
    assert "Safe-for-work" not in prompt
    standard = image_gen.build_scene_prompt(CHARACTER, scenes[0])
    assert "Safe-for-work" in standard and "flirtatious" not in standard


def test_to_jpeg_converts_png():
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGBA", (40, 30), (255, 0, 0, 255)).save(buffer, format="PNG")
    assert image_gen.to_jpeg(buffer.getvalue())[:3] == b"\xff\xd8\xff"


def test_to_jpeg_keeps_original_when_data_is_not_an_image():
    assert image_gen.to_jpeg(b"not an image") == b"not an image"


def test_first_image_reads_gemini_response_parts():
    from types import SimpleNamespace as NS

    response = NS(candidates=[NS(content=NS(parts=[NS(inline_data=None, text="ok"), NS(inline_data=NS(data=b"img"))]))])
    assert image_gen._first_image(response) == b"img"
    assert image_gen._first_image(NS(candidates=None)) is None
