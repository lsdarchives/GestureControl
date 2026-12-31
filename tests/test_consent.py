import pytest

from gesture_control.consent import has_consent


def nobody_asked(question: str) -> str:
    raise AssertionError("the user should not be asked")


@pytest.mark.parametrize("answer", ["y", "Y", " yes "])
def test_a_yes_is_remembered(tmp_path, answer):
    file = tmp_path / "GestureControl" / "consent.txt"

    assert has_consent(file, lambda question: answer)
    assert has_consent(file, nobody_asked)


@pytest.mark.parametrize("answer", ["", "n", "no", "maybe"])
def test_anything_else_means_no_and_is_not_remembered(tmp_path, answer):
    file = tmp_path / "consent.txt"

    assert not has_consent(file, lambda question: answer)
    assert not file.exists()


def test_the_notice_comes_before_the_question(tmp_path, capsys):
    def check_notice(question: str) -> str:
        assert "sends Google data" in capsys.readouterr().out
        return "n"

    has_consent(tmp_path / "consent.txt", check_notice)


def test_nobody_there_to_answer_means_no(tmp_path):
    def no_input(question: str) -> str:
        raise EOFError

    assert not has_consent(tmp_path / "consent.txt", no_input)


def test_a_yes_still_counts_when_it_cannot_be_saved(tmp_path, capsys):
    (tmp_path / "blocked").write_text("a file where the folder should go")

    assert has_consent(tmp_path / "blocked" / "consent.txt", lambda question: "y")
    assert "asked again" in capsys.readouterr().out
