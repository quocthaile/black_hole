"""Read bottom-up RGBA8 and int32 maps, not timing data.

Read frames.csv and the numbered .rgba/.map files from --images.
Return per-frame metrics for images.csv. Example:
python benchmarks/run.py af-analyze --session benchmarks/results/f --analysis-id check --against benchmarks/results/d
"""
import numpy as np

from . import config as af_config
from ..files import number, read_csv, require

FRAME_COLUMNS = "frame azimuth elevation radius width height".split()
DISPLAY = tuple(af_config.SPEC["window"])


def frames(folder, settings):
    """Verify the camera path and buffer sizes before decoding."""
    rows = read_csv(folder / "frames.csv", FRAME_COLUMNS)
    require(
        list(rows[0]) == FRAME_COLUMNS
        and tuple(int(r["frame"]) for r in rows) == af_config.IMAGE_FRAMES,
        "AF_IMAGE_FRAMES",
    )
    for row in rows:
        frame = int(row["frame"])
        pose = tuple(number(row[k]) for k in FRAME_COLUMNS[1:4])
        # The dyadic angles and printed FP32 radius round-trip.
        # A relative tolerance could hide kilometres of drift.
        require(pose == af_config.path_pose(frame), "AF_PATH_POSE")
        reduced = settings["lodEnabled"] and af_config.moving(frame)
        width, height = int(row["width"]), int(row["height"])
        require((width, height) == tuple(settings["lod_compute"] if reduced else settings["compute"]), "AF_IMAGE_LOD")
        for suffix, stride in (("rgba", 4), ("map", 16)):
            require(
                (folder / f"{frame}.{suffix}").stat().st_size == width * height * stride,
                "AF_IMAGE_LENGTH",
            )
    return rows


def read_frame(folder, row, settings):
    """Decode bottom-up diagnostic buffers on the native compute grid.

    Parameters
    ----------
    folder : pathlib.Path
        Directory containing the paired native buffers.
    row : dict
        Frame index and validated compute width W and height H.
    settings : dict
        Solver mode and step and attempt budgets.

    Returns
    -------
    rgba : ndarray, shape (H, W, 4), dtype uint8
        Red, green, blue and alpha in OpenGL row order.
    records : ndarray, shape (H, W, 4), dtype int32
        Little-endian event, object ID, accepted steps and RHS calls
        for the same invocation. The first row is the bottom row.

    Raises
    ------
    ValueError
        If a label, object ID or solver counter is inconsistent.
    """
    frame = int(row["frame"])
    shape = (int(row["height"]), int(row["width"]), 4)
    rgba = np.fromfile(folder / f"{frame}.rgba", dtype=np.uint8).reshape(shape)
    records = np.fromfile(folder / f"{frame}.map", dtype="<i4").reshape(shape)
    event, obj, accepted, rhs = np.moveaxis(records, 2, 0)
    require(np.all((event >= 0) & (event <= 4)), "AF_IMAGE_EVENT")
    require(np.all(np.where(event == 3, (obj >= 0) & (obj < 2), obj == -1)), "AF_IMAGE_OBJECT")
    require(np.all((accepted >= 0) & (accepted <= settings["maxSteps"])), "AF_IMAGE_STEPS")
    if settings["adaptiveEnabled"]:
        require(
            np.all((rhs >= 7 * accepted) & (rhs <= 7 * settings["maxAttempts"])),
            "AF_IMAGE_RHS",
        )
    else:
        # A partial final step is possible after a nonterminal hit
        # or no hit. Boundary and early stops use complete steps.
        require(np.all((rhs >= 6 * accepted) & (rhs <= 6 * accepted + 6)), "AF_IMAGE_RHS")
        finished = (event == 1) | (event == 4)
        if settings["earlyTerminationEnabled"]:
            finished = event != 0
        require(np.all(rhs[finished] == 6 * accepted[finished]), "AF_IMAGE_RHS")
    return rgba, records


def bilinear(rgb, size=DISPLAY):
    """Resample colour at display pixel centres with clamped edges.

    Parameters
    ----------
    rgb : ndarray, shape (H, W, C)
        Native colour channels in byte units.
    size : tuple of int, optional
        Output (width, height), opposite to the array axis order.

    Returns
    -------
    ndarray, shape (height, width, C), dtype float64
        Interpolated values on the original scale, without rounding.

    Notes
    -----
    Map each display centre to the source grid, then subtract half
    a texel to put source centres at integer indices. Filtering rows
    and then columns implements bilinear interpolation.
    """
    image = rgb.astype(np.float64)
    for axis, count in enumerate(reversed(size)):
        source_size = image.shape[axis]
        coordinate = (np.arange(count) + 0.5) * source_size / count - 0.5
        coordinate = np.clip(coordinate, 0, source_size - 1)
        index = np.floor(coordinate).astype(int)
        weight = coordinate - index
        weight = weight[:, None, None] if axis == 0 else weight[None, :, None]
        a = np.take(image, index, axis=axis)
        b = np.take(image, np.minimum(index + 1, source_size - 1), axis=axis)
        image = a + weight * (b - a)
    return image


def nearest(labels, size=DISPLAY):
    """Map display pixel centres to native cells, retaining discrete labels.

    For an exact tie use the cell with the higher index. Integer
    upsampling agrees with repeat. Preserve bottom-up row ordering.
    """
    width, height = size
    rows, cols = labels.shape[:2]
    require(0 < cols <= width and 0 < rows <= height, "AF_DISPLAY_SIZE")
    x = ((2 * np.arange(width, dtype=np.int64) + 1) * cols) // (2 * width)
    y = ((2 * np.arange(height, dtype=np.int64) + 1) * rows) // (2 * height)
    return labels[y[:, None], x[None, :]]


def pixel_diff(a, b):
    """Compare native bytes in input row order without flipping Y."""
    require(a.shape == b.shape, "AF_SAME_GRID")
    # Widen before subtraction so a negative byte delta cannot wrap.
    delta = np.abs(a.astype(np.int16) - b.astype(np.int16))
    mask = np.any(delta != 0, axis=2)
    indices = np.argwhere(mask)
    y, x = map(int, indices[0]) if len(indices) else (None, None)
    return dict(rgba_pixels=len(indices), max_delta=int(delta.max()), first_x=x, first_y=y)


def compare_frame(baseline, candidate, require_exact):
    """Compare colour and event maps without interpolating labels.

    Parameters
    ----------
    baseline, candidate : tuple of ndarray
        Native RGBA8 and int32 record maps from read_frame.
    require_exact : bool
        Require equal native dimensions, RGBA bytes, events and IDs.

    Returns
    -------
    dict
        Native pixel differences, display errors and work deltas.
        Unequal grids have no per-ray comparison. Work deltas are
        candidate totals minus baseline totals.

    Notes
    -----
    RGB MAE averages over all display pixels and three channels on
    the 0-255 scale. Event and ID mismatch fractions each average
    over the two spatial axes after nearest-neighbour expansion.
    Alpha affects exact matching but not RGB MAE.
    """
    rgb0, map0 = baseline
    rgb1, map1 = candidate
    same = rgb0.shape == rgb1.shape
    exact = pixel_diff(rgb0, rgb1) if same else dict.fromkeys(
        ("rgba_pixels", "max_delta", "first_x", "first_y")
    )
    if same and not exact["rgba_pixels"]:
        mae = 0.0
    else:
        mae = float(np.mean(np.abs(bilinear(rgb0[:, :, :3]) - bilinear(rgb1[:, :, :3]))))
    labels0 = nearest(map0[:, :, :2])
    labels1 = nearest(map1[:, :, :2])
    differences = labels0 != labels1
    event_fraction, id_fraction = differences.mean(axis=(0, 1))
    first = np.argwhere(differences.any(axis=2))
    y, x = map(int, first[0]) if len(first) else (None, None)
    fewer = int((map1[:, :, 2] < map0[:, :, 2]).sum()) if same else None
    steps_delta, rhs_delta = map1[:, :, 2:].sum(axis=(0, 1)) - map0[:, :, 2:].sum(axis=(0, 1))
    # The reduced grid has no image quality threshold.
    passed = None
    if require_exact:
        passed = bool(same and not exact["rgba_pixels"] and not len(first))
    return dict(
        **exact,
        mae_rgb=mae,
        event_fraction=float(event_fraction),
        id_fraction=float(id_fraction),
        first_label_x=x,
        first_label_y=y,
        fewer_steps=fewer,
        steps_delta=int(steps_delta),
        rhs_delta=int(rhs_delta),
        passed=passed,
    )


def score(folder, meta, against):
    """Check paired frames at identical camera poses along the path.

    Parameters
    ----------
    folder : pathlib.Path
        Candidate frame directory.
    meta : dict
        Verified configuration and capture settings.
    against : tuple or None
        Control metadata and manifest path, or no comparison.

    Returns
    -------
    list of dict
        One row per saved frame. A/C and B/D require exact matches.
        C/E and D/F require them at rest, including the first frame
        after motion. Reduced and unpaired images have no quality
        verdict, but a missing event on either side still fails.
    """
    rows = frames(folder, meta["settings"])
    if against:
        other, path = against
        reference = frames(path.parent, other["settings"])
        pair = other["config"] + meta["config"]
        require(pair in ("AC", "BD", "CE", "DF"), "AF_IMAGE_PAIR")
    output = []
    for i, row in enumerate(rows):
        frame = int(row["frame"])
        moving = af_config.moving(frame)
        was_moving = frame > 0 and af_config.moving(frame - 1)
        if moving != was_moving:
            phase = "motion_start" if moving else "recovery"
        else:
            phase = "moving" if moving else "static"
        image = read_frame(folder, row, meta["settings"])
        pixels = image[1]
        no_event = int((pixels[:, :, 0] == 0).sum())
        result = dict(
            case=frame,
            frame=frame,
            phase=phase,
            config=meta["config"],
            width=int(row["width"]),
            height=int(row["height"]),
            P=int(pixels.size // 4),
            accepted=int(pixels[:, :, 2].sum()),
            rhs=int(pixels[:, :, 3].sum()),
            no_event=no_event,
            passed=None,
        )
        # Preserve the schema for unpaired frames. A blank field
        # is not a zero error measured against a control.
        result.update(
            dict.fromkeys(
                (
                    "pair",
                    "rgba_pixels",
                    "max_delta",
                    "first_x",
                    "first_y",
                    "mae_rgb",
                    "event_fraction",
                    "id_fraction",
                    "first_label_x",
                    "first_label_y",
                    "fewer_steps",
                    "steps_delta",
                    "rhs_delta",
                )
            )
        )
        if against:
            require(
                all(number(row[key]) == number(reference[i][key]) for key in FRAME_COLUMNS[1:4]),
                "AF_IMAGE_CAMERA",
            )
            base = read_frame(path.parent, reference[i], other["settings"])
            exact = pair in ("AC", "BD") or not moving
            result.update(pair=pair, **compare_frame(base, image, exact))
            if np.any(base[1][:, :, 0] == 0):
                result["passed"] = False
        if no_event:
            result["passed"] = False
        output.append(result)
    return output
