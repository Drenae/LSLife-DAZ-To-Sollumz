"""Install/upgrade test in isolated configuration. Optional session patch path
through LSLIFE_TEST_SESSION_PATCH exercises updating after a temporary hotfix.
"""
import os,sys,pathlib,bpy
root=pathlib.Path.cwd()
assert os.environ.get('BLENDER_USER_CONFIG') and os.environ.get('BLENDER_USER_SCRIPTS')
module='lslife_daz_sollumz'
for fname,ver in [('LSLife_DAZ_to_Sollumz_V5_1_2.zip',(5,1,2)),('LSLife_DAZ_to_Sollumz_V5_1_3.zip',(5,1,3))]:
    assert bpy.ops.preferences.addon_install(filepath=str(root/'release'/fname),overwrite=True)=={'FINISHED'}
    assert bpy.ops.preferences.addon_enable(module=module)=={'FINISHED'}
    addon=sys.modules[module]
    assert addon.bl_info['version']==ver and addon.core.ENGINE_VERSION==ver,(ver,addon.bl_info['version'],addon.core.ENGINE_VERSION)
    assert addon._engine_error() is None
    if ver==(5,1,2) and os.environ.get('LSLIFE_TEST_SESSION_PATCH'):
        path=pathlib.Path(os.environ['LSLIFE_TEST_SESSION_PATCH'])
        exec(compile(path.read_text(encoding='utf-8'),str(path),'exec'))
        assert addon.core.advanced is addon.advanced
        print('SESSION PATCH ACTIVE')
assert addon.core.advanced is addon.advanced
assert addon.advanced.surface is addon.surface
assert addon.surface.__file__.endswith('surface.py')
assert pathlib.Path(addon.core.__file__).is_relative_to(pathlib.Path(os.environ['BLENDER_USER_SCRIPTS']))
assert addon.LSLIFE_OT_convert.bl_idname=='lslife_daz.convert'
print('V5.1.3 INSTALL / UPGRADE PASS')
