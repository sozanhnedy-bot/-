from newsroom import publisher


def test_roundup_title_is_rejected():
    title = "تصريحات لكاسترو بعد هجوم هافانا وسباحة احتجاجية بمضيق هرمز وتطورات واشنطن وطهران"
    assert publisher.title_is_roundup(title) is True


def test_comma_roundup_is_rejected():
    title = "قتلى في غزة، تطورات في السودان، واتفاق اقتصادي في آسيا"
    assert publisher.title_is_roundup(title) is True


def test_single_story_with_and_passes():
    title = "الصين تتوعّد بإجراءات مضادة بعد حظر واشنطن سياراتها حتى 2042"
    assert publisher.title_is_roundup(title) is False


def test_two_part_title_passes():
    title = "مقتل 13 فلسطينياً في غزة، وليبرمان يمهّل «مجلس السلام» حتى أبريل"
    assert publisher.title_is_roundup(title) is False


def test_attribution_segment_is_not_a_story():
    title = "مقتل 13 في غزة، وإصابة 20 آخرين، حسب وزارة الصحة"
    assert publisher.title_is_roundup(title) is False


def test_empty_title_passes():
    assert publisher.title_is_roundup("") is False
