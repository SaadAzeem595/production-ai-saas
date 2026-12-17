import base64
import io
import json
from unittest.mock import Mock

import pytest
from PIL import Image


def completion(content):
    return {"choices": [{"message": {"content": content}}]}


def test_preprocess_image(v1, image, tmp_path):
    tools = v1("src.tools")
    data = base64.b64encode(image.read_bytes()).decode("ascii")
    for source in (str(image), f"data:image/png;base64,{data}"):
        encoded = tools.validate_and_preprocess_image(source)
        with Image.open(io.BytesIO(base64.b64decode(encoded))) as result:
            assert (result.format, result.size) == ("JPEG", (1024, 512))
    corrupt = tmp_path / "corrupt.jpg"
    corrupt.write_bytes(b"synthetic invalid image")
    with pytest.raises(ValueError, match="Invalid or corrupted image"):
        tools.validate_and_preprocess_image(str(corrupt))


@pytest.mark.parametrize(
    ("vision", "expected"),
    [("Apple", "apple"), ("2. Apple, rice, fridge door, glass shelves", "apple, rice")],
)
def test_ingredient_extraction_and_cleanup(v1, image, monkeypatch, vision, expected):
    tools = v1("src.tools")
    mock = Mock(return_value=completion(vision))
    monkeypatch.setattr(tools.litellm, "completion", mock)
    raw = tools.ExtractIngredientsTool.extract_ingredient(image_input=str(image))
    assert tools.FilterIngredientsTool.filter_ingredients(raw_ingredients=raw) == expected
    content = mock.call_args.kwargs["messages"][0]["content"]
    encoded_as_jpeg = content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert encoded_as_jpeg


@pytest.mark.parametrize("response", ["NO_FOOD_DETECTED", "The refrigerator is empty."])
def test_no_food_recipe_stops_before_text(v1, image, monkeypatch, response):
    tools = v1("src.tools")
    mock = Mock(return_value=completion(response))
    monkeypatch.setattr(tools.litellm, "completion", mock)
    result = v1("src.crew").NourishBotRecipeCrew(image_data=str(image)).crew().kickoff()
    assert result.json_dict["recipes"] == []
    assert "No food ingredients" in result.json_dict["message"]
    assert mock.call_count == 1


@pytest.mark.parametrize(
    ("restriction", "filtered"),
    [("", None), ("vegan", "rice"), ("peanut allergy", "rice"), ("vegan", "NO_INGREDIENTS_DETECTED")],
)
def test_recipe_with_optional_dietary_filter(v1, image, monkeypatch, restriction, filtered):
    tools = v1("src.tools")
    recipe = {"title": "Rice bowl", "ingredients": ["rice"], "instructions": "Cook rice."}
    replies = [completion("rice, milk, peanuts")]
    if filtered is not None:
        replies.append(completion(filtered))
    no_match = filtered == "NO_INGREDIENTS_DETECTED"
    if not no_match:
        replies.append(completion(json.dumps({"recipe_suggestions": [recipe]})))
    mock = Mock(side_effect=replies)
    monkeypatch.setattr(tools.litellm, "completion", mock)
    result = v1("src.crew").NourishBotRecipeCrew(str(image), restriction).kickoff()
    assert result.json_dict["recipes"] == ([] if no_match else [recipe])
    assert mock.call_count == len(replies)
    if no_match:
        assert "match your dietary restriction" in result.json_dict["message"]
    else:
        assert "Rice bowl" in v1("ui").format_recipe_output(result.json_dict)
    if filtered is not None:
        restriction_forwarded = restriction in mock.call_args_list[1].kwargs["messages"][0]["content"]
        assert restriction_forwarded
    if filtered == "rice":
        generation_prompt = mock.call_args.kwargs["messages"][0]["content"]
        only_compliant_ingredients_forwarded = "rice" in generation_prompt and "milk" not in generation_prompt
        assert only_compliant_ingredients_forwarded


@pytest.mark.parametrize(
    ("model_reply", "rendered"),
    [
        ('```json\n{"dish":"Rice","portion_size":"One bowl","estimated_calories":123,"nutrients":{"protein":"4 g"}}\n```', "123 kcal"),
        ('{"dish":"No food detected"}', "No Food Detected"),
        ('{"dish":', "Analyzed Meal"),
        ('{"dish":"Rice"}', "Standard Portion"),
    ],
)
def test_analysis_provider_to_renderer(v1, image, monkeypatch, model_reply, rendered):
    tools = v1("src.tools")
    mock = Mock(return_value=completion(model_reply))
    monkeypatch.setattr(tools.litellm, "completion", mock)
    result = v1("src.crew").NourishBotAnalysisCrew(str(image)).kickoff()
    ui = v1("ui")
    assert rendered in ui.format_analysis_output(ui.extract_crew_output_dict(result))
    assert mock.call_count == 1


@pytest.mark.parametrize("payload", [None, {"choices": []}, completion("   ")])
def test_empty_provider_response(v1, monkeypatch, payload):
    tools = v1("src.tools")
    mock = Mock(return_value=payload)
    monkeypatch.setattr(tools.litellm, "completion", mock)
    with pytest.raises(RuntimeError, match="OpenRouter Text Error"):
        tools.call_llm_text("synthetic")
    assert mock.call_count == 3


def test_vision_fallback(v1, monkeypatch):
    tools = v1("src.tools")
    mock = Mock(side_effect=[RuntimeError("403 synthetic"), completion("apple")])
    monkeypatch.setattr(tools.litellm, "completion", mock)
    assert tools.call_llm_vision("synthetic", "encoded") == "apple"
    assert [call.kwargs["model"] for call in mock.call_args_list] == [
        "openrouter/qwen/qwen-2-vl-72b-instruct",
        "openrouter/meta-llama/llama-3.2-11b-vision-instruct",
    ]
    assert all(call.kwargs["timeout"] == 20 for call in mock.call_args_list)


@pytest.mark.parametrize(
    ("error", "message"), [(TimeoutError("timeout"), "Network Timeout"), (RuntimeError("unavailable"), "Vision Error")]
)
def test_vision_exhaustion(v1, monkeypatch, error, message):
    tools = v1("src.tools")
    mock = Mock(side_effect=error)
    monkeypatch.setattr(tools.litellm, "completion", mock)
    with pytest.raises(RuntimeError, match=message):
        tools.call_llm_vision("synthetic", "encoded")
    assert mock.call_count == 5


def test_parser_and_prose_recovery(v1):
    base = v1("src.crew").BaseNourishBotCrew(None)
    assert base._parse_json('prefix {"dish":"Apple"} suffix') == {"dish": "Apple"}
    assert base._parse_json('{"dish":') == {"raw": '{"dish":'}
    recipes = base._extract_recipes_from_text(
        "### Rice Bowl\nIngredients: rice\nInstructions: Cook until tender."
    )
    assert recipes[0]["ingredients"] == ["rice"]
