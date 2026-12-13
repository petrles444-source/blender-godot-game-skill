"""Analytic limb geometry in a single Euclidean space. No scene changes."""
import math

from mathutils import Vector

EPS = 1e-7


def unit(v):
    if v.length < EPS:
        raise ValueError("Degenerate direction. Supply a separate pole or a valid baseline")
    return v.normalized()


def reject(v, axis):
    return v - axis * v.dot(axis)


def solve(a, b, c, target, pole, margin=0.0001):
    """Fixed segment lengths. Projection chooses the pole-side solution."""
    l1, l2 = (b-a).length, (c-b).length
    if not 0 < margin < min(l1, l2):
        raise ValueError("Invalid reach margin or zero-length segment")
    direction = unit(target-a)
    distance = min(max((target-a).length, abs(l1-l2)+margin), l1+l2-margin)
    bend = unit(reject(pole-a, direction))
    along = (l1*l1 - l2*l2 + distance*distance) / (2*distance)
    mid = a + direction*along + bend*math.sqrt(max(0, l1*l1-along*along))
    return mid, a+direction*distance


def blend_weight(frame, start, end, fade):
    if start <= frame <= end:
        return 1.0
    if not fade:
        return 0.0
    x = max(0.0, 1-max(start-frame, frame-end)/fade)
    return x*x*(3-2*x)


def check():
    a, b, c = Vector((0, 0, 0)), Vector((1, 0, 0)), Vector((1, 1, 0))
    for sign in (-1, 1):
        for dist in (0.03, 0.6, 1.7, 3.0):
            j, end = solve(a, b, c, Vector((dist, 0, 0)), Vector((0, 0, sign)))
            assert j.z*sign > 0 and abs(j.length-1) < 1e-5
            assert abs((j-end).length-1) < 1e-5
            assert abs(end.x-min(dist, 1.9999)) < 1e-5
    try:
        solve(a, b, c, c, c)
    except ValueError:
        pass
    else:
        raise AssertionError("Collinear pole was not detected")
    assert [blend_weight(i, 2, 3, 2) for i in range(6)] == [0, 0.5, 1, 1, 0.5, 0]
    print("IK tests passed")


if __name__ == "__main__":
    check()
