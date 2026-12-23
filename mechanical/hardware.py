"""Display-only harness and connector geometry in assembly coordinates (mm).

These are illustrative purchased parts. No meshes here enter the printed
parts or the STEP assembly. Wire lengths are shortened for the preview.
"""

from collections import defaultdict

import numpy as np
import trimesh


# sRGB for the WebGL viewer. Group the solids by their finish to keep the
# number of draw calls low, with stable names for device / mating halves.
PALETTE = {
    "wire": (0.114, 0.137, 0.155),
    "rubber": (0.155, 0.179, 0.201),
    "black": (0.084, 0.097, 0.115),
    "dark": (0.042, 0.046, 0.056),
    "silver": (0.76, 0.81, 0.84),
    "steel": (0.51, 0.56, 0.63),
    "nickel": (0.86, 0.846, 0.801),
    "chrome": (0.683, 0.694, 0.674),
    "gold": (0.995, 0.744, 0.245),
    "white": (0.955, 0.953, 0.908),
    "red": (0.848, 0.145, 0.108),
    "grey": (0.339, 0.383, 0.419),
    "teal": (0.044, 0.709, 0.603),
    "blue": (0.115, 0.449, 0.904),
    "yellow": (0.987, 0.734, 0.105),
    "green": (0.104, 0.707, 0.378),
    "purple": (0.602, 0.351, 0.874),
}


def _box(size, center):
    return trimesh.creation.box(extents=size).apply_translation(center)


def _turn(profile, x=0, h=0, *, sections=40):
    """Revolve a closed radius/axial profile, with local Z towards the tip."""
    return trimesh.creation.revolve(
        np.asarray([*profile, profile[0]], dtype=float), sections=sections
    ).apply_translation([x, h, 0])


def _solid(profile, x=0, h=0, *, sections=40):
    return _turn([(0, profile[0][1]), *profile, (0, profile[-1][1])], x, h, sections=sections)


def _tube(r, start, end, x=0, h=0):
    return _solid([(r, start), (r, end)], x, h, sections=28)


def _knurled(profile, teeth=44):
    """Build radial knurls on a ring. Each row gives root radius, peak radius, Z."""
    count = 2 * teeth
    angles = np.arange(count) * 2 * np.pi / count
    loops, faces = [], []
    for k, (r0, r1, z) in enumerate(profile):
        r = np.where(np.arange(count) % 2, r1, r0)
        loops.append(np.column_stack((r * np.cos(angles), r * np.sin(angles), np.full(count, z))))
        ids = np.arange(count)
        faces += _rings(ids + k * count, ids + ((k + 1) % len(profile)) * count)
    return trimesh.Trimesh(np.vstack(loops), np.vstack(faces), process=False)


def _dc_plug(add):
    """Detached metal DC5521 plug with twin knurled bands and cable spring."""
    for x, wire in ((-1.07, "red"), (1.07, "wire")):
        add(wire, _tube(0.99, -15.0, 8.5, x))
    # Pitch rings stand in for the steel strain-relief spring.
    outer = [(2.44, 0.0)]
    for j in range(16):
        a = j * 0.5
        outer += [(2.69, a + 0.12), (2.69, a + 0.35), (2.44, a + 0.49)]
    add("chrome", _turn([*outer, (2.48, 8.5), (2.10, 8.5), (2.1, 0.0)]))
    add(
        "nickel",
        _solid(
            [
                (3.95, 8.5),
                (4.51, 9.02),
                (4.51, 12.05),
                (4.05, 12.33),
                (4.05, 16.67),
                (4.51, 16.93),
                (4.51, 26.31),
                (4.24, 26.6),
            ],
            sections=48,
        ),
    )
    for z in (12.33, 14.60):
        add(
            "nickel",
            _knurled(
                [
                    (4.08, 4.08, z),
                    (4.25, 4.62, z + 0.25),
                    (4.25, 4.62, z + 1.75),
                    (4.08, 4.08, z + 2.0),
                    (4.06, 4.06, z + 2.0),
                    (4.06, 4.06, z),
                ],
                teeth=38,
            ),
        )
    add("black", _solid([(4.12, 26.60), (3.94, 26.82)]))
    add("chrome", _solid([(3.68, 26.82), (3.58, 27.09)]))
    add(
        "nickel", _turn([(2.75, 27.09), (2.75, 36.03), (2.65, 36.21), (1.05, 36.21), (1.05, 27.09)])
    )
    add("black", _turn([(2.65, 36.21), (2.65, 36.94), (2.46, 37.13), (1.42, 37.13), (1.42, 36.21)]))
    add("steel", _turn([(1.42, 36.21), (1.42, 37.13), (1.05, 37.13), (1.05, 36.21)]))
    return 37.13


def _xh(add):
    """Trial XH two-way socket: 5.7 wide body, 7.5 across rear wings.

    Based on XKB WAFER-XH2.54-NPJK. The 1.8 mm wing depth is provisional.
    Coordinates are (X offset, height from seam, -Y). Only the white nose
    and recessed contacts project out of the face, never the harness.
    """
    # 8.0 mm long housing from Y=5.30 to Y=-2.70. Each wing sits in
    # a dedicated groove at Y=3.50..5.30 between the lip and backstop.
    add("white", _box((5.70, 4.0, 6.0), (0.0, 0.0, -2.30)))
    for side, color in ((-1.0, "red"), (1.0, "wire")):
        x = side * 1.25
        add(color, _tube(0.8, -31.30, -5.30, x))
        add("white", _box((0.90, 4.0, 1.80), (side * 3.30, 0.0, -4.40)))
        # Two upper guide rails and the sloping friction latch.
        add("white", _box((0.55, 0.47, 6.18), (side * 2.46, 2.235, -0.49)))
        # Each terminal is set back inside a square entry.
        add("dark", _box((1.74, 1.74, 0.10), (x, 0.0, 0.75)))
        for d in (-1.0, 1.0):
            add("steel", _box((0.20, 1.20, 1.15), (x + d * 0.57, 0.0, 1.375)))
            add("silver", _box((0.94, 0.20, 1.15), (x, d * 0.50, 1.375)))
        add(
            "white",
            _box((5.70, 1.13, 2.0), (0.0, side * 1.435, 1.70)),
            _box((0.73, 1.74, 2.0), (side * 2.485, 0.0, 1.70)),
        )
    add(
        "white",
        _box((0.76, 1.74, 2.0), (0.0, 0.0, 1.70)),
        _box((3.24, 0.48, 4.43), (0.0, 2.24, -1.375)),
    )
    ramp = _box((3.24, 1.12, 2.87), (0.0, 3.04, -0.595))
    ramp.vertices[(ramp.vertices[:, 1] > 3.0) & (ramp.vertices[:, 2] > 0.0), 1] = 2.59
    add("white", ramp)


def _rings(start, end):
    """Triangle strip joining successive counterclockwise loops."""
    i = np.arange(len(start))
    j = np.roll(i, -1)
    return [
        np.column_stack((start[i], start[j], end[j])),
        np.column_stack((start[i], end[j], end[i])),
    ]


def _jack_nut():
    """Chamfered 14 mm A/F nut with a circular M11 hole, 3 mm thick."""
    count = 48
    theta = np.arange(count) * 2 * np.pi / count
    radius = 7.0 / np.cos((theta % (np.pi / 3)) - np.pi / 6)
    layers = [
        (radius - 0.48, -10.6),
        (radius, -10.26),
        (radius, -7.94),
        (radius - 0.48, -7.60),
        (5.82, -7.60),
        (5.53, -7.89),
        (5.53, -10.31),
        (5.82, -10.60),
    ]
    loops = [
        np.column_stack((r * np.cos(theta), r * np.sin(theta), np.full(count, z)))
        for r, z in layers
    ]
    faces = []
    for k in range(len(layers)):
        ids = np.arange(count)
        faces += _rings(ids + k * count, ids + ((k + 1) % len(layers)) * count)
    return trimesh.Trimesh(np.vstack(loops), np.vstack(faces), process=False)


def _jack(add):
    """Illustrative, front-inserted DC-099. Local +Z faces out towards -Y.

    Assumed front flange 13 x 2.3 mm, M11 thread, 14 mm A/F nut. The washer
    and nut seat inside the 4 mm panel. Verify actual parts before printing.
    """
    add(
        "nickel",
        _knurled(
            [
                (5.95, 5.95, -2.60),
                (6.16, 6.50, -2.33),
                (6.16, 6.50, -0.58),
                (6.03, 6.03, -0.30),
                (3.39, 3.39, -0.30),
                (2.95, 2.95, -0.76),
                (2.95, 2.95, -2.60),
            ],
            teeth=52,
        ),
    )
    add(
        "chrome",
        _turn(
            [
                (7.02, -7.60),
                (7.2, -7.44),
                (7.2, -6.76),
                (7.02, -6.60),
                (5.57, -6.60),
                (5.57, -7.60),
            ],
            sections=56,
        ),
    )
    add("nickel", _jack_nut())
    # Represent threads as pitch rings. The flange, recess and tip remain open.
    thread = [(5.04, -13.50)]
    for j in range(11):
        a = -13.5 + j
        thread.extend([(5.5, a + 0.22), (5.5, a + 0.46), (5.04, a + 0.78)])
    thread.extend([(5.04, -2.60), (2.95, -2.60), (2.95, -13.50)])
    add("chrome", _turn(thread, sections=56))
    add(
        "dark",
        _turn(
            [
                (0.0, -13.50),
                (2.945, -13.5),
                (2.945, -0.77),
                (2.810, -0.90),
                (2.810, -10.9),
                (0.0, -10.9),
            ],
            sections=56,
        ),
    )
    add("nickel", _solid([(1.0, -10.90), (1.0, -1.30), (0.94, -1.15), (0.75, -1.0), (0.40, -0.92)]))
    add("nickel", _solid([(4.53, -17.5), (4.85, -17.2), (4.85, -13.5)], sections=56))
    for sign, insulation in ((-1, "red"), (1, "wire")):
        x = sign * 2.15
        add("black", _solid([(1.04, -23.5), (1.48, -23.1), (1.48, -17.5)], x))
        lead = _tube(0.98, -37.6, -23.5, x)
        lead.vertices[:, 0] -= sign * 1.02 * (-lead.vertices[:, 2] - 23.5) / 14.1
        add(insulation, lead)
    return -0.30


def _capsule(width, height, layers):
    """Extrude a round-ended body; layers are axial position / edge inset."""
    a = np.linspace(-np.pi / 2, np.pi / 2, 21)
    arc = np.column_stack((np.cos(a), np.sin(a)))
    loops, faces = [], []
    n = len(a) * 2
    for k, (z, inset) in enumerate(layers):
        right = arc * (height / 2 - inset) + [(width - height) / 2, 0]
        loops.append(np.column_stack((np.vstack((right, -right)), np.full(n, z))))
        if k:
            indices = np.arange(n) + k * n
            faces += _rings(indices - n, indices)
    i = np.arange(1, n - 1)
    faces += [
        np.column_stack((i * 0, i + 1, i)),
        np.column_stack((i * 0, i, i + 1)) + n * (len(layers) - 1),
    ]
    return trimesh.Trimesh(np.vstack(loops), np.vstack(faces), process=False)


def _ear(seam, radius, screw_x, hole_d):
    """Round end of the trial flange with an approximately 1 mm screw hole."""
    arc = np.linspace(-np.pi / 2, np.pi / 2, 25)
    outer = np.vstack(
        (
            np.column_stack((seam + radius * np.cos(arc), radius * np.sin(arc))),
            np.column_stack((np.full(15, seam), np.linspace(radius, -radius, 17)[1:-1])),
        )
    )
    radii = outer - (screw_x, 0.0)
    hole = (screw_x, 0.0) + hole_d / 2 * radii / np.linalg.norm(radii, axis=1)[:, None]
    loops = [(outer, 0.0), (outer, 1.6), (hole, 1.6), (hole, 0.0)]
    vertices = [np.column_stack((xy, np.full(len(xy), z))) for xy, z in loops]
    n = len(outer)
    faces = []
    for k in range(4):
        faces += _rings(np.arange(n) + k * n, np.arange(n) + ((k + 1) % 4) * n)
    return trimesh.Trimesh(np.vstack(vertices), np.vstack(faces), process=False)


CONTACT_PITCH = 2.25  # Illustrative only. Keep pins, sleeves and wires aligned.


def _magnetic(add, pogo, mag, wall):
    """Ear pitch and holes are approximate. All remaining dimensions are illustrative."""
    width, height = mag["trial_flange"]
    seam = (width - height) / 2
    screw_x = mag["nominal_pitch"] / 2
    ear = _ear(seam, height / 2, screw_x, mag["ear_hole_estimate"])
    nut_r = mag["nut_envelope"] / 2
    add(
        "black",
        _box((2 * seam, height, 1.6), (0, 0, 0.8)),
        ear,
        ear.copy().apply_transform(np.diag([-1.0, -1.0, 1.0, 1.0])),
    )
    add("rubber", _capsule(*mag["trial_back"], [(-5.3, 0.35), (-4.95, 0.0), (0.0, 0.0)]))
    add("black", _capsule(14.4, 5.2, [(1.6, 0.08), (1.85, 0.0), (5.73, 0.0), (6.0, 0.26)]))
    for side in (-1, 1):
        x = side * 5.15
        add("steel", _tube(1.55, 6.0, 6.06, x))
        add("silver", _solid([(1.43, 6.06), (1.33, 6.145)], x))
        if not pogo:
            x = side * screw_x
            # Short visual screws and rear nuts, not a specified screw length.
            add(
                "steel",
                _tube(0.45, -wall - 1.8, 1.6, x),
                _turn(
                    [(nut_r, -wall - 1.4), (nut_r, -wall), (0.55, -wall), (0.55, -wall - 1.4)],
                    x,
                    sections=6,
                ),
            )
            add("silver", _solid([(1.25, 1.6), (1.25, 2.1), (1.15, 2.34), (1.0, 2.48)], x))
            add(
                "dark",
                _box((0.31, 1.72, 0.04), (x, 0, 2.492)),
                _box((1.72, 0.31, 0.04), (x, 0, 2.492)),
            )
    for x in (-CONTACT_PITCH, 0.0, CONTACT_PITCH):
        add("gold", _tube(0.51, -7.35, -5.3, x))
        if pogo:
            add("dark", _tube(0.99, 6.0, 6.14, x))
            add(
                "gold",
                _solid(
                    [
                        (0.88, 6.14),
                        (0.88, 6.67),
                        (0.63, 6.75),
                        (0.63, 7.57),
                        (0.57, 7.8),
                        (0.43, 7.97),
                        (0.2, 8.08),
                    ],
                    x,
                ),
            )
        else:
            add("gold", _solid([(0.91, 6.0), (0.91, 6.11), (0.82, 6.18)], x))
    return 8.08 if pogo else 6.18


def _probe_wire(side):
    """Sweep a 1.5 mm wire from its free end back to the connector pin.

    Local coordinates are X offset, Z offset, -Y. Keep a straight, flat run
    over the whole tie pad, then fan the three short leads out towards the PCB.
    """
    y = np.linspace(38.5, 7.35, 64)

    def ramp(start, stop):
        t = np.clip((y - start) / (stop - start), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    converge, release = ramp(9.75, 16.4), ramp(24.6, 37.9)
    spread = CONTACT_PITCH + (1.8 - CONTACT_PITCH) * converge + 2.0 * release
    path = np.column_stack((side * spread, -3.60 * converge + 4.5 * release, -y))
    tangent = np.gradient(path, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    up = np.cross(tangent, [1.0, 0.0, 0.0])
    up /= np.linalg.norm(up, axis=1)[:, None]
    right = np.cross(up, tangent)
    n = 20
    a = 2 * np.pi * np.arange(n) / n
    loops = path[:, None, :] + 0.75 * (
        right[:, None, :] * np.cos(a)[:, None] + up[:, None, :] * np.sin(a)[:, None]
    )
    faces = []
    for k in range(len(path) - 1):
        row = np.arange(n) + k * n
        faces += _rings(row, row + n)
    i = np.arange(1, n - 1)
    faces += [
        np.column_stack((i * 0, i + 1, i)),
        np.column_stack((i * 0, i, i + 1)) + (len(path) - 1) * n,
    ]
    return trimesh.Trimesh(loops.reshape(-1, 3), np.vstack(faces), process=False)


def _probe_tie():
    """2.5 mm tie at Y=18.5. Lower span runs through the Z=16..19.6 slot."""

    # Rounded rectangular strap, with a constant 0.50 mm wall.
    def loop(r, y):
        a = np.linspace(0, np.pi / 2, 8)
        result = []
        for i, (x, z) in enumerate(((5.35, 23.8), (-5.35, 23.8), (-5.35, 19.75), (5.35, 19.75))):
            angle = a + i * np.pi / 2
            result.append(
                np.column_stack(
                    (x + r * np.cos(angle), z - 27.4 + r * np.sin(angle), np.full(len(a), -y))
                )
            )
        return np.vstack(result)

    loops = [loop(1.3, 19.75), loop(1.3, 17.25), loop(0.8, 17.25), loop(0.8, 19.75)]
    n = len(loops[0])
    faces = []
    for k in range(4):
        faces += _rings(np.arange(n) + k * n, np.arange(n) + ((k + 1) % 4) * n)
    return trimesh.Trimesh(np.vstack(loops), np.vstack(faces), process=False)


def _probe_leads(add):
    # Illustration colours only. They do not specify the terminal assignment.
    for side, color in zip((-1, 0, 1), ("yellow", "green", "purple")):
        add(color, _probe_wire(side))
        add(
            "black",
            _turn(
                [
                    (0.93, -9.72),
                    (0.93, -7.44),
                    (0.76, -6.86),
                    (0.76, -5.94),
                    (0.53, -5.94),
                    (0.53, -7.26),
                    (0.76, -7.34),
                    (0.76, -9.72),
                ],
                side * CONTACT_PITCH,
                sections=24,
            ),
        )
    add("black", _probe_tie(), _box((2.8, 2.52, 3.45), (5.84, -2.71, -18.5)))


def hardware(
    device_female=(True, True, True), *, magnetic, abc_wall_mm, xh_centres=(102.0, 114.0), xh_z=38.0
):
    """Return name -> (closed triangular mesh, sRGB), including detached mates.

    The names preceding the first underscore identify each cable end:
    dc1, dc2, dc3, xh1, xh2, abc face outwards and mate1, mate2, mate3, magmate
    face back towards the box. Each mating face has a 6 mm display gap.
    """
    result = {}
    batch = defaultdict(list)

    def add(color, *parts):
        batch[color].extend(parts)

    def place(prefix, x, y, z, facing_out=True):
        s = 1 if facing_out else -1
        transform = [[1, 0, 0, x], [0, 0, -s, y], [0, s, 0, z], [0, 0, 0, 1]]
        for color, pieces in batch.items():
            mesh = trimesh.util.concatenate(pieces).apply_transform(transform)
            result[prefix + "_" + color] = mesh, PALETTE[color]
        batch.clear()

    if tuple(device_female) != (True, True, True):
        raise ValueError("WaterAE V3.5 uses three device-side panel jacks.")
    for i, x in enumerate((34, 58, 82), 1):
        tip = _jack(add)
        place(f"dc{i}", x, 0.0, 31.0)
        mate_tip = _dc_plug(add)
        place(f"mate{i}", x, -tip - 6.0 - mate_tip, 31.0, False)
    for i, x in enumerate(xh_centres, 1):
        _xh(add)
        place(f"xh{i}", x, 0.0, xh_z)
    tip = _magnetic(add, False, magnetic, abc_wall_mm)
    _probe_leads(add)
    place("abc", magnetic["x"], 0.0, magnetic["z"])
    mate_tip = _magnetic(add, True, magnetic, abc_wall_mm)
    place("magmate", magnetic["x"], -tip - 6.0 - mate_tip, magnetic["z"], False)
    return result
