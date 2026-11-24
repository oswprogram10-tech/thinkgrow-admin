"""The operator console ("관리실") stylesheet keeps its own --adm-* tokens in sync."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS = json.loads((ROOT / "docs/design/admin-room-tokens.json").read_text(encoding="utf-8"))


def compact(value):
    return re.sub(r"\s+", "", value)


def adm_block(css, selector):
    """The block for `selector` that declares --adm-* tokens (the shared --tg-* block comes first)."""
    for match in re.finditer(r"(?<![-\w])" + re.escape(selector) + r"\s*\{(.*?)\}", css, re.S):
        declarations = {name: compact(value)
                        for name, value in re.findall(r"(--[A-Za-z0-9-]+)\s*:\s*([^;]+);", match.group(1))}
        if any(name.startswith("--adm-") for name in declarations):
            return declarations
    raise AssertionError(f"missing --adm-* CSS block: {selector}")


class TestAdminRoomTokens:
    @classmethod
    def setup_class(cls):
        cls.css = (ROOT / "web/src/style.css").read_text(encoding="utf-8")
        cls.light = adm_block(cls.css, ":root")
        cls.dark = adm_block(cls.css, ':root[data-theme="dark"]')

    def test_light_and_fixed_tokens_match(self):
        expected = {**TOKENS["fixed"], **{name: value["light"] for name, value in TOKENS["themed"].items()}}
        for name, value in expected.items():
            assert name in self.light, name
            assert self.light[name] == compact(value), name

    def test_dark_tokens_match(self):
        for name, value in TOKENS["themed"].items():
            assert name in self.dark, name
            assert self.dark[name] == compact(value["dark"]), name

    def test_no_extra_tokens_in_css(self):
        assert set(self.light) == set(TOKENS["fixed"]) | set(TOKENS["themed"])
        assert set(self.dark) == set(TOKENS["themed"])

    def test_shared_token_block_stays_first(self):
        # tests/test_design_tokens.py reads the first :root block, so it must stay the shared one.
        first = re.search(r":root\s*\{(.*?)\}", self.css, re.S).group(1)
        assert "--tg-bg" in first and "--adm-" not in first

    def test_screen_rules_use_only_admin_tokens(self):
        # Outside the two token blocks at the top, screen rules must not read --tg-* or legacy variables.
        end_of_tokens = self.css.index(":root[data-theme=\"dark\"] {", self.css.index("--adm-bg: #efe7da"))
        rules = self.css[self.css.index("}", end_of_tokens) + 1:]
        legacy = r"var\(--(?:tg-|primary|bg-main|bg-card|text-main|text-muted|border|danger|success|warning|radius)"
        assert not re.search(legacy, rules)
