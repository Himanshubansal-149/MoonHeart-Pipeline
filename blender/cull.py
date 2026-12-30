"""Drop scenery the camera can never see, so EEVEE has less to draw. The picture stays the same.

Every tree, flower, grass clump and plant is a point of a geometry-nodes instancer (spirit_world.instancer).
A point is kept when, for ANY of the given camera views (start, middle, end of a clip):
- the point itself is inside the view, widened by MARGIN on every side, or
- any part of its shadow is (the sun is low, so trees outside the frame throw long shadows into it), or
- it is close to the camera (NEAR metres), where big trees can lean into the frame from outside.
Everything else is removed from the instancer mesh. EEVEE's reflections and GI are screen-space, so things
outside the view never show in them anyway.
"""
import math

import bpy
import numpy as np
from mathutils import Vector

MARGIN = 0.35          # fraction of the frame added on each side
NEAR = 14.0            # metres: always keep what is this close to the camera
TALL = 12.0            # metres: the tallest instance, for the shadow length


def snapshot(cam):
    """The camera's current view, for cull()."""
    bpy.context.view_layer.update()
    return (cam.matrix_world.copy(), cam.data.lens, cam.data.sensor_width, cam.data.clip_end)


def _shadow_vec(sc):
    sun = next((o for o in sc.objects if o.type == "LIGHT" and o.data.type == "SUN"), None)
    if sun is None:
        return None
    d = sun.matrix_world.to_3x3() @ Vector((0, 0, -1))          # direction the light travels
    el = max(math.radians(3.0), math.asin(min(1.0, max(-1.0, -d.z))))
    horiz = Vector((d.x, d.y, 0))
    if horiz.length < 1e-6:
        return None
    return horiz.normalized() * min(250.0, TALL / math.tan(el))


def cull(sc, cam, views, verbose=True):
    """views: list of snapshot(cam). Restores the camera afterwards."""
    keep_state = snapshot(cam)
    shadow = _shadow_vec(sc)
    m = MARGIN
    total = kept = 0
    for ob in list(sc.objects):
        if ob.type != "MESH" or not any(md.type == "NODES" and md.name == "inst" for md in ob.modifiers):
            continue
        me = ob.data
        n = len(me.vertices)
        if n < 50:
            continue
        mw = np.array(ob.matrix_world)
        co = np.empty(n * 3, np.float32)
        me.vertices.foreach_get("co", co)
        P = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        probes = [P, P + np.array([0, 0, TALL * 0.5])]
        if shadow is not None:
            probes += [P + np.array(shadow) * f for f in (0.25, 0.5, 0.75, 1.0)]
        keep = np.zeros(n, bool)
        for (cmw, lens, sw, cend) in views:
            cam.matrix_world = cmw
            cam.data.lens, cam.data.sensor_width = lens, sw
            bpy.context.view_layer.update()
            fr = [Vector(c) for c in cam.data.view_frame(scene=sc)]
            fx0, fx1 = min(c.x for c in fr), max(c.x for c in fr)
            fy0, fy1 = min(c.y for c in fr), max(c.y for c in fr)
            fz = -fr[0].z
            inv = np.array(cmw.inverted())
            keep |= np.linalg.norm(P - np.array(cmw.translation), axis=1) < NEAR
            for Q in probes:
                L = Q @ inv[:3, :3].T + inv[:3, 3]
                z = -L[:, 2]
                ok = z > 0.01
                zz = np.where(ok, z, 1.0)
                u = (L[:, 0] / zz * fz - fx0) / (fx1 - fx0)
                v = (L[:, 1] / zz * fz - fy0) / (fy1 - fy0)
                keep |= ok & (u >= -m) & (u <= 1 + m) & (v >= -m) & (v <= 1 + m)
        idx = np.nonzero(keep)[0].tolist()
        total += n
        kept += len(idx)
        if len(idx) == n:
            continue
        attrs = {}
        for name, typ in (("ix", "INT"), ("sc", "FLOAT"), ("rz", "FLOAT")):
            a = me.attributes.get(name)
            if a is None:
                continue
            vals = [0] * n if typ == "INT" else [0.0] * n
            a.data.foreach_get("value", vals)
            attrs[name] = (typ, [vals[i] for i in idx])
        co = [tuple(P0) for P0 in co.reshape(-1, 3)[idx]]
        new = bpy.data.meshes.new(me.name + "_cull")
        new.from_pydata(co, [], [])
        for name, (typ, vals) in attrs.items():
            new.attributes.new(name, typ, "POINT").data.foreach_set("value", vals)
        ob.data = new
    cam.matrix_world = keep_state[0]
    cam.data.lens, cam.data.sensor_width = keep_state[1], keep_state[2]
    bpy.context.view_layer.update()
    if verbose:
        print(f"CULL kept {kept} of {total} scenery points ({100 * kept / max(total, 1):.0f}%)", flush=True)
    return kept, total
