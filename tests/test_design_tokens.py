"""The admin console stylesheet keeps the shared design tokens in sync."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS = json.loads((ROOT / "docs/design/tokens.json").read_text(encoding="utf-8"))


def block(css, selector):
    match = re.search(r"(?<![-\w])" + re.escape(selector) + r"\s*\{(.*?)\}", css, re.S)
    if not match:
        raise AssertionError(f"missing CSS block: {selector}")
    declarations = {}
    for name, value in re.findall(r"(--[A-Za-z0-9-]+)\s*:\s*([^;]+);", match.group(1)):
        declarations[name] = re.sub(r"\s+", "", value)
    return declarations


class TestDesignTokens:
    @classmethod
    def setup_class(cls):
        cls.css = (ROOT / "web/src/style.css").read_text(encoding="utf-8")
        cls.light = block(cls.css, ":root")
        cls.dark = block(cls.css, ':root[data-theme="dark"]')

    def test_fixed_and_light_tokens_match(self):
        expected = {**TOKENS["fixed"],
                    **{name: value["light"] for name, value in TOKENS["themed"].items()}}
        for name, value in expected.items():
            assert name in self.light, name
            assert self.light[name] == re.sub(r"\s+", "", value), name

    def test_dark_tokens_match(self):
        for name, value in TOKENS["themed"].items():
            assert name in self.dark, name
            assert self.dark[name] == re.sub(r"\s+", "", value["dark"]), name

    def test_legacy_variables_point_at_new_tokens(self):
        for name in ("--primary", "--bg-main", "--bg-card", "--text-main",
                     "--text-muted", "--border", "--radius"):
            assert name in self.light, name
            assert "var(--tg-" in self.light[name], name
