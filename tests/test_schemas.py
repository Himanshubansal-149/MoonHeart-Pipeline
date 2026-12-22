import copy

import pytest
from pydantic import ValidationError

from ytp.llm import extract_json
from ytp.schemas import ScriptOutput, TopicsOutput

from .conftest import script_output, topics_output


def test_valid_topics_and_script_pass():
    TopicsOutput.model_validate(topics_output())
    ScriptOutput.model_validate(script_output())


def test_topics_need_exactly_ten():
    d = topics_output()
    d["topics"] = d["topics"][:9]
    with pytest.raises(ValidationError):
        TopicsOutput.model_validate(d)


def test_topic_needs_two_sources_and_valid_scores():
    d = topics_output()
    d["topics"][0]["sources"] = ["https://a.dev"]
    with pytest.raises(ValidationError):
        TopicsOutput.model_validate(d)
    d = topics_output()
    d["topics"][0]["scores"]["demand"] = 6
    with pytest.raises(ValidationError):
        TopicsOutput.model_validate(d)


def test_invented_search_volume_rejected():
    d = topics_output()
    d["topics"][0]["why_now"] = "It gets 40k monthly searches right now"
    with pytest.raises(ValidationError, match="search-volume"):
        TopicsOutput.model_validate(d)


def test_extra_keys_rejected():
    d = topics_output()
    d["topics"][0]["search_volume"] = 1000
    with pytest.raises(ValidationError):
        TopicsOutput.model_validate(d)


def test_bad_message_recipient_rejected():
    d = topics_output()
    d["messages"][0]["to"] = "youtube"
    with pytest.raises(ValidationError):
        TopicsOutput.model_validate(d)


@pytest.mark.parametrize("wps", [40, 120])
def test_script_word_count_bounds(wps):
    with pytest.raises(ValidationError, match="words"):
        ScriptOutput.model_validate(script_output(words_per_scene=wps))


def test_script_no_welcome_opening():
    with pytest.raises(ValidationError, match="welcome"):
        ScriptOutput.model_validate(script_output(narration_extra="Hey guys, welcome to my channel."))


def test_sourced_claim_needs_url():
    d = script_output()
    d["scenes"][0]["claims"][0]["source_url"] = None
    with pytest.raises(ValidationError, match="no source_url"):
        ScriptOutput.model_validate(d)


def test_analogy_may_lack_url():
    d = script_output()
    d["scenes"][0]["claims"].append({"text": "Air acts like a sieve for light", "status": "analogy"})
    ScriptOutput.model_validate(d)


def test_old_tutorial_fields_rejected():
    d = script_output()
    d["scenes"][0]["exact_commands"] = ["pip install x"]
    with pytest.raises(ValidationError):
        ScriptOutput.model_validate(d)


def test_chapters_must_reference_real_scenes():
    d = script_output()
    d["chapters"][0]["scene_ids"] = ["s99"]
    with pytest.raises(ValidationError, match="unknown scenes"):
        ScriptOutput.model_validate(d)


def test_three_distinct_titles_under_100_chars():
    d = script_output()
    d["title_options"][2] = d["title_options"][0]
    with pytest.raises(ValidationError):
        ScriptOutput.model_validate(d)
    d = copy.deepcopy(script_output())
    d["title_options"][0] = "x" * 101
    with pytest.raises(ValidationError):
        ScriptOutput.model_validate(d)


def test_extract_json_handles_fences_and_prose():
    assert extract_json('Here you go:\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": {"b": 2}} hope that helps') == {"a": {"b": 2}}
    with pytest.raises(ValueError):
        extract_json("no json here")
