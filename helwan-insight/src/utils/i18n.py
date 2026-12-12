"""Tiny dictionary-based translation layer (English / Arabic) used by the whole app."""
from utils.strings_en import EN
from utils.strings_ar import AR

LANGUAGES = {"en": "English", "ar": "العربية"}
STRINGS = {"en": EN, "ar": AR}
_lang = "en"


def set_language(code):
    global _lang
    _lang = code if code in LANGUAGES else "en"


def get_language():
    return _lang


def is_rtl():
    return _lang == "ar"


def tr_lang(lang, key, **kw):
    text = STRINGS.get(lang, {}).get(key) or STRINGS["en"].get(key) or key
    try:
        return text.format(**kw) if kw else text
    except (KeyError, IndexError, ValueError):
        return text


def tr(key, **kw):
    return tr_lang(_lang, key, **kw)


def setup_translation(locale_code, domain=None):
    """Backwards compatible helper: returns a translate function."""
    set_language(locale_code)
    return lambda key, **kw: tr(key, **kw)
