from freefall.parser import ParseError, parse_action
import pytest


W, H = 1280, 720


def test_parse_click_json():
    action = parse_action('{"action":"click","x":100,"y":200,"reason":"Save"}', W, H, "pixels")
    assert action.type.value == "click"
    assert (action.x, action.y) == (100, 200)
    assert action.reason == "Save"


def test_parse_markdown_fence_and_aliases():
    raw = """Sure.
```json
{"action":"left_click","coordinate":[10, 20]}
```
"""
    action = parse_action(raw, W, H, "pixels")
    assert action.type.value == "click"
    assert (action.x, action.y) == (10, 20)


def test_parse_type_key_scroll_wait_done():
    typed = parse_action('{"action":"type","text":"hello"}', W, H)
    assert typed.text == "hello"
    keys = parse_action('{"action":"hotkey","keys":"Ctrl+S"}', W, H)
    assert keys.keys == ["ctrl", "s"]
    scroll = parse_action('{"action":"scroll","direction":"down","x":5,"y":5}', W, H, "pixels")
    assert scroll.dy < 0
    wait = parse_action('{"action":"wait","seconds":1.5}', W, H)
    assert wait.seconds == 1.5
    done = parse_action('{"action":"done","reason":"finished"}', W, H)
    assert done.type.value == "done"


def test_parse_line_click():
    action = parse_action("click 40, 50", W, H, "pixels")
    assert (action.x, action.y) == (40, 50)


def test_norm1000_coords():
    action = parse_action('{"action":"click","x":500,"y":500}', 1001, 1001, "norm1000")
    assert (action.x, action.y) == (500, 500)


def test_bbox_center():
    action = parse_action('{"action":"click","bbox_2d":[10, 20, 30, 40]}', W, H, "pixels")
    assert (action.x, action.y) == (20, 30)


def test_reject_unknown():
    with pytest.raises(ParseError):
        parse_action("I am not sure what to do", W, H)


def test_clamp_pixels():
    action = parse_action('{"action":"click","x":9999,"y":-4}', W, H, "pixels")
    assert action.x == W - 1
    assert action.y == 0
