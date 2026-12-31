import gesture_control


def test_package_is_installed_with_a_version():
    assert gesture_control.__version__.count(".") == 2
