"""The one tool list as this server reads it (ADR-0183, `anisotropy_mcp/tool_list.py`): an entry by its id, its words for this door and an
argument's description, and an id the file lacks refused by name. Each group's own test holds its hand-written tools to their entries."""

import pytest

from anisotropy_mcp import tool_list


def test_an_entry_is_read_by_its_id_with_its_words_and_an_arguments_description():
    entry = tool_list.listed("part.read_part")
    assert entry["name"] == "read_part" and "mcp" in entry["doors"]
    assert tool_list.words("part.read_part") == entry["words"]
    assert tool_list.argument("part.read_part", "step_path") == entry["input"]["properties"]["step_path"]["description"]


def test_an_id_or_an_argument_the_list_lacks_is_refused_by_name():
    with pytest.raises(KeyError, match="no_such.tool"):
        tool_list.listed("no_such.tool")
    with pytest.raises(KeyError, match="no_such_argument"):
        tool_list.argument("part.read_part", "no_such_argument")
