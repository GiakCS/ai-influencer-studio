"""Prompt construction for smartphone-style photos."""
import base64
import io
import random
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
import image_gen  # noqa: E402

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


def test_to_jpeg_converts_png():
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGBA", (40, 30), (255, 0, 0, 255)).save(buffer, format="PNG")
    b64, mime = image_gen.to_jpeg(base64.b64encode(buffer.getvalue()).decode(), "image/png")
    assert mime == "image/jpeg"
    assert base64.b64decode(b64)[:3] == b"\xff\xd8\xff"


def test_to_jpeg_keeps_original_when_data_is_not_an_image():
    original = base64.b64encode(b"not an image").decode()
    assert image_gen.to_jpeg(original, "image/png") == (original, "image/png")
