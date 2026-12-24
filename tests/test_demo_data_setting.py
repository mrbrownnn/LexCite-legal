"""Nhãn "Demo data" ở trang quản trị: cờ DEMO_DATA rõ ràng, mặc định bật khi ENV=dev."""
from apps.api.settings import Settings


def test_demo_data_defaults_to_dev_only():
    assert Settings(ENV="dev", _env_file=None).demo_data is True
    assert Settings(ENV="staging", _env_file=None).demo_data is False
    assert Settings(ENV="test", _env_file=None).demo_data is False


def test_demo_data_explicit_flag_wins():
    assert Settings(ENV="dev", DEMO_DATA=False, _env_file=None).demo_data is False
    assert Settings(ENV="staging", DEMO_DATA=True, _env_file=None).demo_data is True
