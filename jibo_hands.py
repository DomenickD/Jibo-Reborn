"""Local still-image gesture estimator. Never writes the input to disk."""
import base64, io, math, threading
from pathlib import Path

lock = threading.Lock()
detector = None

HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)

_GAMMA_LUT = [min(255, int(round(((i / 255.0) ** 0.55) * 255.0))) for i in range(256)] * 3

def init():
    global detector
    if detector is None:
        import mediapipe as mp
        v = mp.tasks.vision
        model = Path(__file__).resolve().parents[2]/'work'/'hand_landmarker.task'
        detector = v.HandLandmarker.create_from_options(v.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model.read_bytes()),
            num_hands=2, min_hand_detection_confidence=.52, min_hand_presence_confidence=.60))

def _low_light(im):
    from PIL import ImageEnhance, ImageOps
    lifted = im.point(_GAMMA_LUT)
    lifted = ImageOps.autocontrast(lifted, cutoff=1)
    lifted = ImageEnhance.Contrast(lifted).enhance(1.25)
    return ImageEnhance.Sharpness(lifted).enhance(1.3)

def _prep_for_detect(im):
    from PIL import Image
    if max(im.size) < 800:
        return im.resize((im.width * 2, im.height * 2), Image.Resampling.LANCZOS)
    return im

def analyze(encoded):
    from PIL import Image, ImageOps
    import mediapipe as mp
    import numpy as np
    with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True))) as f:
        if f.width * f.height > 12000000:
            return None
        base_img = ImageOps.exif_transpose(f).convert("RGB")
        base_img.thumbnail((1280, 1280))
    w, h = base_img.size
    enhanced = ImageOps.autocontrast(base_img, cutoff=1)
    low_light = _low_light(base_img)
    crop_specs = [
        (round(0.18 * w), round(0.05 * h), round(0.82 * w), round(0.95 * h)),
        (0, round(0.05 * h), round(0.64 * w), round(0.95 * h)),
        (round(0.36 * w), round(0.05 * h), w, round(0.95 * h)),
        (round(0.25 * w), round(0.15 * h), round(0.75 * w), round(0.85 * h)),
    ]

    def variants():
        yield ('full', (0, 0, w, h), _prep_for_detect(base_img))
        yield ('autocontrast', (0, 0, w, h), _prep_for_detect(enhanced))
        yield ('low-light', (0, 0, w, h), _prep_for_detect(low_light))
        # Square regions avoid letterboxing a small hand in the detector.
        # Grayscale helps when JPEG chroma is noisy in dim light.
        gray = ImageOps.autocontrast(base_img.convert('L')).convert('RGB')
        from PIL import ImageStat
        ceiling = max(1, ImageStat.Stat(base_img.convert('L')).extrema[0][1])
        if ceiling < 220:
            bright = base_img.point([min(255, round(v * 245 / ceiling)) for v in range(256)] * 3)
            yield ('light correction', (0, 0, w, h), bright)
            for scale in (1, 0.85, 0.65, 0.45):
                side = max(1, round(min(w, h) * scale))
                for center in (0.5, 0.38, 0.62):
                    left = min(w - side, max(0, round(center * w - side / 2)))
                    top = (h - side) // 2
                    box = (left, top, left + side, top + side)
                    yield ('light correction zoom', box, bright.crop(box))
        for fraction in (1, 0.834, 0.667, 0.5, 0.389, 0.306):
            side = max(1, round(min(w, h) * fraction))
            top = (h - side) // 2
            left = (w - side) // 2
            box = (left, top, left + side, top + side)
            yield ('center zoom', box, enhanced.crop(box))
            yield ('low-light zoom', box, gray.crop(box))
        for center in (0.42, 0.58, 0.25, 0.75):
            for fraction in (0.8, 0.45, 0.35, 0.28):
                side = max(1, round(min(w, h) * fraction))
                top = (h - side) // 2
                left = min(w - side, max(0, round(center * w - side / 2)))
                box = (left, top, left + side, top + side)
                yield ('side zoom', box, enhanced.crop(box))
                yield ('low-light side', box, gray.crop(box))
        for idx, box in enumerate(crop_specs, 1):
            yield (f'low-light-crop{idx}', box, _prep_for_detect(low_light.crop(box)))
        for idx, box in enumerate(crop_specs, 1):
            yield (f'autocontrast-crop{idx}', box, _prep_for_detect(enhanced.crop(box)))
    votes = {}
    fallback = None
    with lock:
        init()
        for label, crop_box, attempt in variants():
            result = detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.array(attempt)))
            if not result.hand_landmarks:
                continue
            candidate = _measure(result, crop_box, label, attempt.size, w, h)
            if candidate['reason'] == 'ok':
                matches = votes.setdefault(candidate['count'], [])
                matches.append(candidate)
                if len(matches) >= 2:
                    return matches[0]
                # Recheck a single distant hand using its position in the original frame.
                if len(candidate['hands']) == 1:
                    bounds = candidate['hands'][0]['box']
                    for crop in _hand_crops(bounds, w, h):
                        tile = ImageOps.autocontrast(base_img.crop(crop))
                        check = detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.array(tile)))
                        if len(check.hand_landmarks) == 1:
                            second = _measure(check, crop, 'hand zoom', tile.size, w, h)
                            if second['count'] == candidate['count']:
                                return candidate
            if fallback is None:
                fallback = candidate
            if len(result.hand_landmarks) > 1:
                return candidate
    if votes:
        uncertain = next(iter(votes.values()))[0]
        uncertain.update(reason='ambiguous', count=None)
        for hand in uncertain['hands']:
            hand.update(status='ambiguous', fingers=None)
        return uncertain
    return fallback or {'count': None, 'hands': [], 'variant': 'none', 'reason': 'no_hand', 'size': (w, h)}

def _hand_crops(bounds, width, height):
    left, top, right, bottom = bounds
    cx = (left + right) * width / 2
    cy = (top + bottom) * height / 2
    span = max((right - left) * width, (bottom - top) * height)
    for factor in (1.8, 2.4):
        side = min(width, height, round(factor * span))
        x = max(0, min(width - side, round(cx - side / 2)))
        y = max(0, min(height - side, round(cy - side / 2)))
        yield (x, y, x + side, y + side)

def _measure(result, crop_box, label, size, w, h):
    x0, y0, x1, y1 = crop_box
    cw = max(1, x1 - x0)
    ch = max(1, y1 - y0)
    det_w, det_h = size
    min_palm = max(18.0, det_h * 0.035)

    hands_list = []
    total = 0
    overall_reason = 'ok'

    for hand in result.hand_landmarks:
        pts = [(p.x * det_w, p.y * det_h) for p in hand]
        norm_pts = [(min(1.0, max(0.0, (x0 + p.x * cw) / w)),
                     min(1.0, max(0.0, (y0 + p.y * ch) / h))) for p in hand]
        xs = [pt[0] for pt in norm_pts]
        ys = [pt[1] for pt in norm_pts]
        box = (min(xs), min(ys), max(xs), max(ys))

        def dist(a, b): return math.dist(pts[a], pts[b])
        def angle(a, b, c):
            cosine = (dist(a, b) ** 2 + dist(b, c) ** 2 - dist(a, c) ** 2) / max(1, 2 * dist(a, b) * dist(b, c))
            return math.degrees(math.acos(min(1, max(-1, cosine))))

        status = 'ok'
        hand_fingers = 0
        extended = [False, False, False, False, False]

        if dist(0, 9) < min_palm:
            status = 'too_small'
        elif any(min(p.x, p.y, 1 - p.x, 1 - p.y) < 0.006 for p in hand):
            status = 'clipped'

        # Thumb (index 0)
        spread = dist(4, 5) / max(1, dist(5, 17))
        if angle(2, 3, 4) > 140 and spread > 0.72 and dist(4, 17) > dist(3, 17) * 1.04:
            extended[0] = True
            hand_fingers += 1

        # Index, middle, ring, pinky (indices 1..4)
        for fi, i in enumerate((8, 12, 16, 20), 1):
            straight = angle(i - 3, i - 2, i)
            ratio = dist(0, i) / max(dist(0, i - 2), 1)
            if straight > 142 and ratio > 1.10:
                extended[fi] = True
                hand_fingers += 1
            elif straight > 132 and ratio > 1.05:
                if status == 'ok':
                    status = 'ambiguous'

        if status != 'ok':
            if overall_reason == 'ok':
                overall_reason = status
            hand_count = None
        else:
            hand_count = hand_fingers
            total += hand_fingers

        hands_list.append({
            'points': norm_pts,
            'extended': extended,
            'fingers': hand_count,
            'box': box,
            'status': status,
        })

    return {
        'count': total if overall_reason == 'ok' else None,
        'hands': hands_list,
        'variant': label,
        'reason': overall_reason,
        'size': (w, h),
    }

def count(encoded):
    result = analyze(encoded)
    return result['count'] if result else None
