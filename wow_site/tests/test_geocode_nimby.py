from scripts.geocode_nimby import extra_queries, proper_address


def test_extra_queries_drop_city_and_village():
    assert "三重區三和路" in extra_queries("新北市三重區三和路4段81-1號")
    assert "金山區玉爐路" in extra_queries("新北市金山區五湖里玉爐路7號")
    assert "淡水區北勢子" in extra_queries("新北市淡水區中和里北勢子19-1號")


def test_proper_address_rejects_descriptive_locations():
    assert proper_address("新北市新莊區壽山路162-1號")
    assert not proper_address("新北市秀峰路 85 巷進入，鄰近新店區第六公墓")
