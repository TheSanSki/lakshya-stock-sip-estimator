"""News pipeline pieces (section 6.10) on hand-made synthetic headlines."""

import pytest

from lakshya.news.entities import EntityMatcher, seed_from_nse_equity_list
from lakshya.news.lexicon import Lexicon
from lakshya.news.simhash import cluster, hamming, normalise, shingles, simhash

M = EntityMatcher(
    [
        ("HDFCBANK", "HDFC Bank"),
        ("HDFCLIFE", "HDFC Life"),
        ("HDFC", "HDFC"),
        ("LT", "Larsen & Toubro"),
        ("LT", "L&T"),
        ("LT", "LT"),
        ("INFY", "Infosys"),
        ("TCS", "TCS"),
        ("SBIN", "SBI"),
        ("SBIN", "State Bank of India"),
    ]
)


def test_longest_alias_wins():
    assert M.match("HDFC Bank shares rise") == ["HDFCBANK"]
    assert M.match("HDFC Life and HDFC Bank both gain") == ["HDFCLIFE", "HDFCBANK"]


def test_word_boundaries_and_case():
    assert M.match("infosys rises") == ["INFY"]
    assert M.match("Infosystems is not Infosys Ltd") == ["INFY"]
    assert M.match("Tcsx and xtcs") == []
    assert M.match("State Bank of India results") == ["SBIN"]


def test_short_alias_only_as_upper_case_symbol():
    assert M.match("LT order book grows") == ["LT"]
    assert M.match("Lt Gen retires") == []  # 'Lt' is not the upper-case symbol
    assert M.match("L&T wins order") == ["LT"]


def test_multi_symbol_headline():
    assert M.match("TCS, Infosys and L&T lead the Sensex") == ["TCS", "INFY", "LT"]


def test_seed_from_nse_list(tmp_path):
    p = tmp_path / "EQUITY_L.csv"
    p.write_text("SYMBOL,NAME OF COMPANY, SERIES\nABCX,Abc Synthetic Industries Limited,EQ\n")
    assert seed_from_nse_equity_list(p) == [("ABCX", "Abc Synthetic Industries")]


def test_normalise_strips_source_and_punctuation():
    assert (
        normalise("Infosys Q3: profit up 12% - The Economic Times", "The Economic Times") == "infosys q3 profit up 12"
    )


def test_simhash_identical_and_formatting_variants():
    a = "Infosys raises full-year revenue guidance after strong quarter"
    assert hamming(simhash(normalise(a)), simhash(normalise(a))) == 0
    variant = "INFOSYS raises full year revenue guidance, after strong quarter! - Mint"
    assert hamming(simhash(normalise(a)), simhash(normalise(variant, "Mint"))) <= 3


def test_simhash_unrelated_far_apart():
    pairs = [
        ("Infosys raises full-year revenue guidance", "Monsoon expected to reach Kerala two days early"),
        ("HDFC Bank quarterly profit rises 18 percent", "Government cuts excise duty on petrol and diesel"),
        ("Reliance to demerge its financial services arm", "Gold prices hit record as rupee weakens"),
    ]
    for a, b in pairs:
        assert hamming(simhash(normalise(a)), simhash(normalise(b))) > 3


def test_shingles():
    assert shingles("a b c d") == ["a b c", "b c d"]
    assert shingles("a b") == ["a b"]


def test_union_find_clustering():
    h1 = simhash("infosys raises full year revenue guidance")
    h2 = simhash("monsoon expected to reach kerala early")
    items = [
        {"id": "b", "published_at": "2026-12-10T10:00:00+05:30", "fingerprint": h1},
        {"id": "a", "published_at": "2026-12-10T09:00:00+05:30", "fingerprint": h1},
        {"id": "c", "published_at": "2026-12-10T11:00:00+05:30", "fingerprint": h2},
        {"id": "d", "published_at": "2026-12-14T11:00:00+05:30", "fingerprint": h1},  # same text, > 72 h later
    ]
    ids = cluster(items)
    assert ids == {"a": "a", "b": "a", "c": "c", "d": "d"}


def test_union_find_transitive():
    base = 0b0
    items = [
        {"id": "x", "published_at": "2026-01-01T00:00:00+00:00", "fingerprint": base},
        {"id": "y", "published_at": "2026-01-01T01:00:00+00:00", "fingerprint": 0b111},  # 3 from x
        {"id": "z", "published_at": "2026-01-01T02:00:00+00:00", "fingerprint": 0b111111},  # 3 from y, 6 from x
    ]
    assert set(cluster(items).values()) == {"x"}


def test_lexicon_score():
    lex = Lexicon(frozenset({"gain", "beats"}), frozenset({"loss", "fire"}))
    assert lex.score("Profit beats estimates on gain") == pytest.approx(2 / 3)
    assert lex.score("Loss after fire") == pytest.approx(-2 / 3)
    assert lex.score("Shares flat") == 0
    assert lex.label("loss") == "negative"


@pytest.mark.slow
def test_finbert_scores_obvious_headlines():
    from lakshya.news import sentiment

    out = sentiment.score_texts(
        ["Company profit soars to record high, beats estimates", "Company posts huge loss, shares crash"]
    )
    assert out[0]["label"] == "positive" and out[1]["label"] == "negative"
    assert out[0]["score"] == pytest.approx(out[0]["p_pos"] - out[0]["p_neg"], abs=1e-3)


def test_eval_metrics_hand_checked():
    from lakshya.jobs.evaluate_sentiment import accuracy, macro_f1

    y = ["positive", "positive", "negative", "neutral"]
    p = ["positive", "negative", "negative", "neutral"]
    assert accuracy(y, p) == 0.75
    # positive: P=1, R=0.5, F1=2/3; negative: P=0.5, R=1, F1=2/3; neutral: F1=1
    assert macro_f1(y, p) == pytest.approx((2 / 3 + 2 / 3 + 1) / 3)
