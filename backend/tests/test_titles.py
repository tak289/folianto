import pytest

from folianto.titles import display_title, is_junk_title, title_from_path

# Made-up metadata titles of the kinds that say nothing about the document. Real manuals are
# checked in test_public_manuals.py.
JUNK = [
    None,
    "",
    "  ",
    "1",
    "114",
    "Ab",
    "Title",
    "Untitled",
    "Druck",
    "Service Manual",
    "Bedienungsanleitung",
    "47110815-16",  # article number
    "4711ABC9XY_202405",  # article number and date
    "XR7",  # one word with digits: a model number
    "ACME_DRILL_V2.1_FINAL_2021",  # underscores: a file name
    "DX 18V-160 C_4711A52F_201903",
    "1A23B4567_NOVA series_300x285mm_V0_20210805",
    "CX5000_100214_双向Instruction Manual_V.76",
    "AB12V-5-27C_QSG_4711A89N_230903.indd",  # layout file
    "Nova_Bedienungsanleitung_2014_Final.indd",
    "12345678_TV00.book",
    "1234 567 890_QR.eps",
    "XC3000 manual.pdf",
    "Microsoft Word - Anleitung_Wasserkocher_K100_de_en_fr",
    "https://www.example.com/manuals/acme-x100.html",
    "未命名 -1",  # "untitled"
    "目  录",  # "contents"
    "X1说明书-1",  # "manual"
    "AB-100 说明书EU 2024-11-6转曲",  # "outlined" (fonts turned into curves)
]

# Made-up metadata titles worth showing.
GOOD = [
    "Handbuch ACME Router 7000",
    "Gebrauchsanleitung Geschirrspüler GS 45 | ACME",
    "ACME Bluetooth Headphone Amplifier Instruction Manual",
    "ACME Color Laser Printer MFP 4300/fdw-EMEA",
    "500 sheet tray Installation Guide - WW",
    "Waschmaschine WTX",
    "XYZ 30 LE (-309) - Buch",
]


@pytest.mark.parametrize("title", JUNK)
def test_junk_titles(title: str | None) -> None:
    assert is_junk_title(title)


@pytest.mark.parametrize("title", GOOD)
def test_good_titles(title: str) -> None:
    assert not is_junk_title(title)


@pytest.mark.parametrize(
    ("path", "title"),
    [
        (
            "ACME/ACME_WT9000_Waschtrockner_UserManual.pdf",
            "ACME WT9000 Waschtrockner UserManual",
        ),
        ("ACME_12V-5-27_C_Betriebsanleitung.PDF", "ACME 12V-5-27 C Betriebsanleitung"),
        ("acme-xr7-user-guide.pdf", "acme xr7 user guide"),
        (
            "x/ACME H 7000 Backofen Gebrauchsanweisung.pdf",
            "ACME H 7000 Backofen Gebrauchsanweisung",
        ),
        ("ACME DX 18V-50 - 4711A7NE.pdf", "ACME DX 18V-50 - 4711A7NE"),
        ("a/__weird__  name_.pdf", "weird name"),
        ("noextension", "noextension"),
        ("_.pdf", "_.pdf"),
    ],
)
def test_title_from_path(path: str, title: str) -> None:
    assert title_from_path(path) == title


def test_display_title() -> None:
    assert display_title(" Handbuch ACME Router 7000 ", "a/b.pdf") == "Handbuch ACME Router 7000"
    assert display_title("Title", "a/acme-xr7-user-guide.pdf") == "acme xr7 user guide"
    assert display_title(None, "a/b_c.pdf") == "b c"
