"""Blender (headless) bone-heat skin weights for the human body.

usage: blender -b --python bl_weights.py -- in.npz out.npz
in.npz: V (n,3) welded body vertices, F (m,3) triangles, names (k,), heads (k,3), tails (k,3), parents (k,) (-1 = none)
out.npz: Wt (n,k) weights (rows may be zero where heat failed)
glTF space (+Y up, +Z forward) is converted to Blender space (+Z up, -Y forward) and back.
"""
import sys
import bpy
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
d = np.load(argv[0], allow_pickle=True)
V, F = d['V'], d['F']
names, heads, tails, parents = list(d['names']), d['heads'], d['tails'], d['parents']
to_bl = lambda p: np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)

bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new('Body')
me.from_pydata([tuple(v) for v in to_bl(V)], [], [tuple(int(i) for i in f) for f in F])
me.update()
ob = bpy.data.objects.new('Body', me)
bpy.context.scene.collection.objects.link(ob)
arm = bpy.data.armatures.new('Rig')
ao = bpy.data.objects.new('Rig', arm)
bpy.context.scene.collection.objects.link(ao)
bpy.context.view_layer.objects.active = ao
bpy.ops.object.mode_set(mode='EDIT')
eb = {}
H, T = to_bl(heads), to_bl(tails)
for i, n in enumerate(names):
    b = arm.edit_bones.new(n)
    b.head = tuple(H[i]); b.tail = tuple(T[i])
    eb[n] = b
for i, n in enumerate(names):
    if parents[i] >= 0:
        eb[n].parent = eb[names[parents[i]]]
bpy.ops.object.mode_set(mode='OBJECT')
for o in bpy.context.scene.objects:
    o.select_set(False)
ob.select_set(True); ao.select_set(True)
bpy.context.view_layer.objects.active = ao
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
Wt = np.zeros((len(V), len(names)), np.float32)
gi = {g.index: names.index(g.name) for g in ob.vertex_groups if g.name in names}
for v in me.vertices:
    for ge in v.groups:
        if ge.group in gi:
            Wt[v.index, gi[ge.group]] = ge.weight
np.savez(argv[1], Wt=Wt)
print('weights: vertices with no weight', int((Wt.sum(1) == 0).sum()), 'of', len(V))
