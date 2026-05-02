from invoice_review.schema import parse_clock_loose


def test_parse_clock_loose_handles_hh_mm_and_ampm_and_compact():
    assert parse_clock_loose("06:31")[0] and parse_clock_loose("06:31")[0].hour == 6
    t, err = parse_clock_loose("3:05 PM")
    assert err is None and t.hour == 15 and t.minute == 5
    t2, err2 = parse_clock_loose("0830")
    assert err2 is None and t2.hour == 8 and t2.minute == 30
