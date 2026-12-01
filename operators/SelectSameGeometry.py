import bpy


def _clean(value):
    """Normalizes -0.0 to 0.0."""
    return 0.0 if abs(value) < 1e-9 else value


def _snap(value, step):
    """Snaps a value to a grid of the given step (for tolerance comparison)."""
    if step > 0:
        value = round(round(value / step, 4) * step, 6)
    return _clean(value)


def mesh_signature(obj, pos_variation, use_uv, uv_variation, use_vertex_colors):
    """Geometry signature of a mesh for object comparison.

    pos_variation — vertex coordinate tolerance (meters, 0 = exact match);
    uv_variation — UV coordinate tolerance (unitless).
    """
    key = []

    # Vertices: sorted list so order does not affect the result
    coords = sorted(
        (_snap(v.co.x, pos_variation), _snap(v.co.y, pos_variation), _snap(v.co.z, pos_variation))
        for v in obj.data.vertices
    )
    key.append(("V", tuple(coords)))

    # Edges: set of normalized index pairs
    edges = set()
    for e in obj.data.edges:
        a, b = e.vertices
        if a > b:
            a, b = b, a
        edges.add((a, b))
    key.append(("E", tuple(sorted(edges))))

    # Faces: set of vertex index tuples
    faces = set()
    for p in obj.data.polygons:
        faces.add(tuple(p.vertices))
    key.append(("F", tuple(sorted(faces))))

    # UV layers
    if use_uv:
        uv_layers = []
        for uv in obj.data.uv_layers:
            loops = tuple(
                (_snap(d.uv.x, uv_variation), _snap(d.uv.y, uv_variation))
                for d in uv.data
            )
            uv_layers.append((uv.name, loops))
        key.append(("UV", tuple(uv_layers)))

    # Vertex colors
    if use_vertex_colors:
        color_layers = []
        for layer in obj.data.color_attributes:
            colors = tuple(
                (
                    _clean(round(d.color[0], 4)),
                    _clean(round(d.color[1], 4)),
                    _clean(round(d.color[2], 4)),
                    _clean(round(d.color[3], 4)),
                )
                for d in layer.data
            )
            color_layers.append((layer.name, colors))
        key.append(("VC", tuple(color_layers)))

    return tuple(key)


class OBJECT_OT_select_same_geometry(bpy.types.Operator):
    bl_idname = "object.select_same_geometry"
    bl_label = "Select Same Geometry"
    bl_description = (
        "Selects objects with similar geometry but different object data "
        "(mesh). Tolerances apply to vertex coordinates and UV."
    )
    bl_options = {'REGISTER', 'UNDO'}

    same_geometry: bpy.props.BoolProperty(
        name="Same geometry (vertex, edge, face)",
        description="Compare geometry: vertices, edges, faces",
        default=True,
    )

    position_variation: bpy.props.FloatProperty(
        name="Position variation",
        description="Allowed vertex coordinate deviation (cm)",
        default=0.01,
        min=0.0,
        subtype='DISTANCE',
    )

    same_uv: bpy.props.BoolProperty(
        name="Same UV",
        description="Compare UV layouts",
        default=True,
    )

    uv_position_variation: bpy.props.FloatProperty(
        name="UV position variation",
        description="Allowed UV coordinate deviation (unitless)",
        default=0.0001,
        min=0.0,
    )

    same_vertex_colors: bpy.props.BoolProperty(
        name="Same vertex colors",
        description="Compare vertex colors",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return (
            context.mode == 'OBJECT'
            and len([o for o in context.selected_objects if o.type == 'MESH']) >= 1
        )

    def execute(self, context):
        selected = [o for o in context.selected_objects if o.type == 'MESH']

        if not self.same_geometry:
            self.report({'WARNING'}, "Geometry comparison is disabled")
            return {'CANCELLED'}

        # Position tolerance is given in centimeters — convert to meters
        pos_variation_m = self.position_variation / 100.0

        groups = {}  # signature -> [objects]
        for obj in selected:
            try:
                sig = mesh_signature(
                    obj,
                    pos_variation_m,
                    self.same_uv,
                    self.uv_position_variation,
                    self.same_vertex_colors,
                )
            except Exception as ex:
                self.report({'WARNING'}, f"Error processing {obj.name}: {ex}")
                continue
            groups.setdefault(sig, []).append(obj)

        to_select = set()
        group_count = 0
        for objs in groups.values():
            if len(objs) < 2:
                continue
            # Duplicates only if the objects have different data blocks
            data_names = {obj.data.name for obj in objs}
            if len(data_names) <= 1:
                continue
            group_count += 1
            for obj in objs:
                to_select.add(obj.name)

        if not to_select:
            self.report({'INFO'}, "No objects with identical geometry found")
            return {'CANCELLED'}

        # Reset selection and apply the new one
        for obj in selected:
            obj.select_set(False)
        for name in to_select:
            obj = bpy.data.objects.get(name)
            if obj:
                obj.select_set(True)

        active = context.view_layer.objects.active
        if not (active and active.name in to_select):
            context.view_layer.objects.active = bpy.data.objects[next(iter(to_select))]

        self.report(
            {'INFO'},
            f"Found {group_count} group(s) with identical geometry, "
            f"{len(to_select)} object(s) selected"
        )
        return {'FINISHED'}
