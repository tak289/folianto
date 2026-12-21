from folianto.language import FALLBACK_CONFIG, detect_language, search_config
from tests.helpers import ENGLISH, GERMAN


def test_detects_german_and_english() -> None:
    assert detect_language(GERMAN) == "de"
    assert detect_language(ENGLISH) == "en"


def test_short_text_has_no_language() -> None:
    assert detect_language("Seite 1") is None


def test_search_config_for_known_and_unknown_languages() -> None:
    assert search_config("de") == "german"
    assert search_config("en") == "english"
    assert search_config("xx") == FALLBACK_CONFIG
    assert search_config(None) == FALLBACK_CONFIG


def test_detects_only_known_languages() -> None:
    # A list of words the full model files under Guadeloupean Creole.
    assert detect_language("Pince Coupe-fil Tournevis Lime Scie Ouvre-boîte " * 3) in {
        "fr",
        "de",
        "en",
        "es",
        "it",
    }
