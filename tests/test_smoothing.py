"""Tests for the temporal reading smoother."""

from analog_dial_reader.smoothing import ReadingSmoother


def test_first_value_returned_as_is():
    smoother = ReadingSmoother(window=3)
    assert smoother.update(4.2) == 4.2


def test_median_of_buffer():
    smoother = ReadingSmoother(window=3)
    smoother.update(1.0)
    smoother.update(3.0)
    assert smoother.update(5.0) == 3.0  # median(1, 3, 5)


def test_window_slides():
    smoother = ReadingSmoother(window=3)
    for v in (1.0, 3.0, 5.0):
        smoother.update(v)
    # Window now holds the last three: 3, 5, 7 -> median 5.
    assert smoother.update(7.0) == 5.0


def test_median_rejects_single_outlier():
    smoother = ReadingSmoother(window=3)
    smoother.update(2.0)
    smoother.update(2.0)
    assert smoother.update(99.0) == 2.0  # spike does not move the median
