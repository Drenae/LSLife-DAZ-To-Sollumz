import bpy,pathlib
p=pathlib.Path.cwd()/'release/LSLife_DAZ_to_Sollumz_V5_1.zip'
assert bpy.ops.preferences.addon_install(filepath=str(p),overwrite=True)=={'FINISHED'}
assert bpy.ops.preferences.addon_enable(module='lslife_daz_sollumz')=={'FINISHED'}
import lslife_daz_sollumz as addon
assert addon.bl_info['version']==(5,1,0)
assert hasattr(bpy.context.scene,'lslife_daz_settings')
s=bpy.context.scene.lslife_daz_settings
assert s.resolution=='1024'
assert s.output_dir==r'E:\Blender\DAZ_Sollumz',repr(s.output_dir)
assert hasattr(bpy.types,'LSLIFE_PT_daz_main')
assert bpy.ops.preferences.addon_disable(module='lslife_daz_sollumz')=={'FINISHED'}
assert not hasattr(bpy.context.scene,'lslife_daz_settings')
print("ZIP INSTALL / ENABLE / DISABLE PASS")
