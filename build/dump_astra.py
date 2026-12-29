"""Dump every mesh of the Astra base (world space, glTF axes) to an .npz for analysis outside Blender."""
import bpy, numpy as np, sys
out = sys.argv[sys.argv.index("--") + 1]
dg = bpy.context.evaluated_depsgraph_get()
data = {}
for o in bpy.data.objects:
    if o.type != 'MESH':
        continue
    me = o.data
    M = np.array(o.matrix_world)
    V = np.array([v.co for v in me.vertices]); V = (M[:3, :3] @ V.T).T + M[:3, 3]
    V = np.stack([V[:, 0], V[:, 2], -V[:, 1]], 1)  # Blender z-up -Y-forward -> glTF y-up +z-forward
    me.calc_loop_triangles()
    T = np.array([t.vertices[:] for t in me.loop_triangles])
    TM = np.array([t.material_index for t in me.loop_triangles])
    mats = [s.material.name if s.material else "" for s in o.material_slots]
    key = o.name.replace(" ", "_").replace("•", "").replace("|", "")
    data[key + "__V"] = V; data[key + "__T"] = T; data[key + "__TM"] = TM
    data[key + "__mats"] = np.array(mats)
np.savez(out, **data)
print("dumped", len(data) // 4)
