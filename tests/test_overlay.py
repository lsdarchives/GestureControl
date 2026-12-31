import numpy as np

from gesture_control.app import sign_list
from gesture_control.config import load_settings
from gesture_control.hand_shapes import Point, Sign
from gesture_control.overlay import BAR_HEIGHT, MENU_WIDTH, WIDTH, MenuView, View, draw, sign_name


def test_the_preview_is_small_and_leaves_the_camera_picture_alone():
    picture = np.full((480, 640, 3), 90, np.uint8)

    preview = draw(picture, View(points=[Point(0.5, 0.5)] * 21, frames_per_second=30))

    assert preview.shape == (WIDTH * 480 // 640, WIDTH, 3)
    assert (picture == 90).all()


def test_points_outside_the_picture_are_fine():
    draw(np.zeros((480, 640, 3), np.uint8), View(points=[Point(-0.2, 1.3)] * 21))


def test_every_state_can_be_drawn():
    picture = np.zeros((480, 640, 3), np.uint8)
    for paused in (False, True):
        view = View(sign=Sign.FIST, progress=1.0, closing=True, message="Closing", paused=paused)
        draw(picture, view)


def test_sign_names():
    assert sign_name(None) == "No hand"
    assert sign_name(Sign.POINT_RIGHT) == "Point right"


def test_the_sign_list_fits_in_the_preview():
    lines = sign_list(load_settings())

    assert 22 + 21 * (len(lines) - 1) < WIDTH * 480 // 640 - BAR_HEIGHT
    draw(np.zeros((480, 640, 3), np.uint8), View(help=lines))


def test_the_preview_grows_for_the_menu():
    names = ["YouTube", "An app with a very long name that has to shrink"]
    menu = MenuView(names, hovered=1, progress=0.5, pointer=(1.2, -0.1))

    preview = draw(np.zeros((480, 640, 3), np.uint8), View(menu=menu))

    assert preview.shape[1] == MENU_WIDTH
