"""Pure window sizing, screen clamping, splitter scaling, and state persistence."""


def _valid_pair(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    try:
        first, second = int(value[0]), int(value[1])
    except (TypeError, ValueError):
        return None
    if first <= 0 or second <= 0:
        return None
    return first, second


def fit_window(desired_size, minimum_size, available_rect, frame_margins=(16, 48), parent_rect=None, default_size=None):
    avail_x, avail_y, avail_w, avail_h = (int(v) for v in available_rect)
    frame_w, frame_h = max(0, int(frame_margins[0])), max(0, int(frame_margins[1]))
    max_client_w = max(1, avail_w - frame_w)
    max_client_h = max(1, avail_h - frame_h)

    raw_min = _valid_pair(minimum_size) or (1, 1)
    min_w = min(raw_min[0], max_client_w)
    min_h = min(raw_min[1], max_client_h)

    raw_desired = _valid_pair(desired_size) or _valid_pair(default_size) or (min_w, min_h)
    width = max(min_w, min(raw_desired[0], max_client_w))
    height = max(min_h, min(raw_desired[1], max_client_h))

    anchor_x, anchor_y, anchor_w, anchor_h = parent_rect or available_rect
    outer_w, outer_h = width + frame_w, height + frame_h
    centered_x = int(anchor_x) + (int(anchor_w) - outer_w) // 2
    centered_y = int(anchor_y) + (int(anchor_h) - outer_h) // 2

    max_x = max(avail_x, avail_x + avail_w - outer_w)
    max_y = max(avail_y, avail_y + avail_h - outer_h)
    x = max(avail_x, min(centered_x, max_x))
    y = max(avail_y, min(centered_y, max_y))
    return {
        'size': (width, height),
        'minimum_size': (min_w, min_h),
        'position': (x, y),
    }


def scale_split(saved_split, total_width, default_split=(400, 640)):
    fallback = _valid_pair(default_split) or (400, 640)
    try:
        width = int(total_width)
    except (TypeError, ValueError):
        width = 0
    if width <= 0:
        return list(fallback)
    pair = _valid_pair(saved_split) or fallback
    total = pair[0] + pair[1]
    left = max(1, min(width - 1, round(width * pair[0] / total))) if width > 1 else 1
    right = max(1, width - left) if width > 1 else 1
    return [left, right]


def record_window_state(data, size_key, maximized_key, normal_size, is_maximized, is_minimized=False):
    updated = dict(data)
    valid_size = _valid_pair(normal_size)
    if valid_size is not None and not is_minimized:
        updated[size_key] = [valid_size[0], valid_size[1]]
    elif valid_size is not None and size_key not in updated:
        updated[size_key] = [valid_size[0], valid_size[1]]
    updated[maximized_key] = bool(is_maximized)
    return updated


