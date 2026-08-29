import trimesh

g = trimesh.load(r"<repo>\trellis2\outputs\sample.glb")
geoms = g.geometry if hasattr(g, 'geometry') else {'mesh': g}
print("geometries:", list(geoms.keys()))
for name, mesh in geoms.items():
    print(f"[{name}] verts={len(mesh.vertices)} faces={len(mesh.faces)} uv={mesh.visual.uv is not None}")
    mat = getattr(mesh.visual, 'material', None)
    if mat is not None:
        print("  material:", type(mat).__name__)
        base = getattr(mat, 'baseColorTexture', None)
        mr = getattr(mat, 'metallicRoughnessTexture', None)
        print("  baseColorTexture:", 'YES' if base is not None else 'no')
        print("  metallicRoughnessTexture:", 'YES' if mr is not None else 'no')
        print("  metallic factor:", getattr(mat, 'metallicFactor', None), "| roughness factor:", getattr(mat, 'roughnessFactor', None))
print("GLB VERIFIED")
