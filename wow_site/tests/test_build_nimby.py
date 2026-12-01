from scripts.build_nimby import BBOX, clean_address, in_service_area, twd97_to_wgs84


def test_clean_address_strips_postal_code_and_newlines():
    assert clean_address("100 臺北市大安區\n復興南路 1 號") == "臺北市大安區 復興南路 1 號"


def test_service_area_covers_both_cities():
    assert in_service_area(25.01, 121.46)  # 板橋
    assert in_service_area(25.03, 121.56)  # 臺北
    assert not in_service_area(22.63, 120.30)  # 高雄
    assert BBOX[0] < BBOX[2] and BBOX[1] < BBOX[3]


def test_twd97_conversion_stays_inside_taipei():
    lat, lng = twd97_to_wgs84(302000, 2770000)
    assert 24.9 < lat < 25.2
    assert 121.4 < lng < 121.7
