import bpy

from .SelectSameGeometry import mesh_signature


class OBJECT_OT_share_same_geometry_data(bpy.types.Operator):
    bl_idname = "object.share_same_geometry_data"
    bl_label = "Find Duplicate Geometry and Share Object Data"
    bl_description = (
        "Finds identical geometry among selected objects and makes them share "
        "a common data block (mesh). Duplicate data blocks are merged into one."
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

        unique_before = len({obj.data.name for obj in selected})
        merged = 0

        # In each group with identical geometry, keep the first-created
        # data block and reuse it for the rest.
        for objs in groups.values():
            if len(objs) < 2:
                continue
            data_names = {obj.data.name for obj in objs}
            if len(data_names) <= 1:
                continue

            # Main data block — from the object with the lowest creation index
            main_data = min(objs, key=lambda o: o.data.index).data

            for obj in objs:
                if obj.data == main_data:
                    continue
                old_data = obj.data
                obj.data = main_data  # the old data block is removed when users == 0
                if old_data.users > 0:
                    self.report(
                        {'WARNING'},
                        f"Data {old_data.name} was not deleted — other objects still use it"
                    )
                merged += 1

        unique_after = len({obj.data.name for obj in selected})

        if merged == 0:
            self.report({'INFO'}, "No geometry duplicates found")
            return {'CANCELLED'}

        # Select all affected objects
        touched = {o.name for objs in groups.values() if len(objs) > 1
                   for o in objs}
        for obj in selected:
            obj.select_set(False)
        for name in touched:
            obj = bpy.data.objects.get(name)
            if obj:
                obj.select_set(True)

        active = context.view_layer.objects.active
        if not (active and active.name in touched):
            context.view_layer.objects.active = bpy.data.objects[next(iter(touched))]

        self.report(
            {'INFO'},
            f"Merged {merged} object(s) onto shared data. "
            f"Unique object data: {unique_before} before, {unique_after} after"
        )
        return {'FINISHED'}
