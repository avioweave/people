import bpy, sys
for o in sorted(bpy.data.objects, key=lambda o: o.name):
    me = o.data if o.type == 'MESH' else None
    print(o.name, o.type, 'parent=' + (o.parent.name if o.parent else '-'),
          'verts=%d faces=%d' % (len(me.vertices), len(me.polygons)) if me else '',
          'mods=' + ','.join(m.type + ('(%s)' % getattr(m, 'levels', '')) for m in o.modifiers),
          'scale=' + str(tuple(round(x, 3) for x in o.scale)), 'mats=' + ','.join(s.material.name for s in o.material_slots if s.material) if me else '',
          'sk=%d' % (len(me.shape_keys.key_blocks) if me and me.shape_keys else 0) if me else '')
