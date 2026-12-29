"""Export a stage .blend to GLB. Usage: bl.sh in.blend --python build/export_glb.py -- out.glb [lod]
Hidden helper collections (_ref, _lod_*) are never exported. For lod=medium/low the matching head replaces the high
head and big static meshes are decimated."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]
lod = argv[1] if len(argv) > 1 else "high"
anim = "--anim" in argv

for img in bpy.data.images:
    if img.packed_file is None and img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
        img.reload()
    print("image", img.name, img.filepath, "packed" if img.packed_file else "")
for c in bpy.data.collections:
    if c.name.startswith("_"):
        for o in list(c.objects):
            o.hide_set(True); o.hide_viewport = True
for lc in bpy.context.view_layer.layer_collection.children:
    if lc.name.startswith("_"):
        lc.exclude = True

if lod != "high":
    hi = bpy.data.objects["Head"]
    lo = bpy.data.objects["Head_" + lod]
    for c in list(lo.users_collection):
        c.objects.unlink(lo)
    bpy.context.scene.collection.objects.link(lo)
    lo.hide_viewport = False; lo.hide_set(False)
    lo.parent = hi.parent
    if hi.parent:
        lo.matrix_parent_inverse = hi.matrix_parent_inverse.copy()
    bpy.data.objects.remove(hi)
    lo.name = "Head"
    ratio = {"medium": 0.55, "low": 0.25}[lod]
    for o in bpy.data.objects:
        if o.type == "MESH" and o.visible_get() and o.name in ("Jumpsuit", "Belt", "Collar", "Cuffs", "KneeRings", "Boots", "Emblem", "Ears", "Antennae", "Eyebrows", "Teeth", "Tongue", "MouthCavity", "Body", "Eyes"):
            if o.data.shape_keys:
                continue
            m = o.modifiers.new("lod", "DECIMATE"); m.ratio = ratio
            m.use_collapse_triangulate = False

kw = dict(filepath=out, export_format="GLB", use_visible=True, export_apply=True if lod != "high" else False,
          export_texcoords=True, export_normals=True, export_tangents=False, export_materials="EXPORT",
          export_image_format="WEBP", export_image_quality=88, export_cameras=False, export_lights=False,
          export_yup=True, export_skins=True, export_morph=True, export_morph_normal=True,
          export_try_sparse_sk=True, export_animations=anim, export_extras=True)
if anim:
    kw.update(export_animation_mode="ACTIONS", export_force_sampling=True, export_frame_step=1, export_anim_single_armature=True,
              export_reset_pose_bones=True, export_optimize_animation_size=True)
try:
    bpy.ops.export_scene.gltf(**kw)
except TypeError as e:
    print("export kw issue", e)
    for k in ("export_try_sparse_sk", "export_image_quality"):
        kw.pop(k, None)
    bpy.ops.export_scene.gltf(**kw)
print("EXPORTED", out, os.path.getsize(out))
