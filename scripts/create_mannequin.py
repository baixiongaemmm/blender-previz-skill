"""Build the approved neutral ten-part mannequin in a fresh Blender process.
This script resets the scene. It never reconstructs source-video motion.
"""
import bpy,sys,json,argparse
from pathlib import Path
from mathutils import Vector,Matrix
parser=argparse.ArgumentParser()
parser.add_argument('--output',required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
out=Path(args.output).expanduser().resolve()
if out.exists():raise FileExistsError('Refusing to overwrite '+str(out))
root=Path(__file__).resolve().parents[1]
CFG=json.loads((root/'assets/model-profile.json').read_text(encoding='utf-8'))
palette=json.loads((root/'assets/semantic-palette.json').read_text(encoding='utf-8'))['srgb_0_255']
HR=CFG['head_radius']
bpy.ops.wm.read_factory_settings(use_empty=True)
def linear(rgb):
 return tuple((v/255/12.92) if v/255<=.04045 else ((v/255+.055)/1.055)**2.4 for v in rgb)
def material(name,rgb):
 m=bpy.data.materials.new(name);c=(*linear(rgb),1);m.diffuse_color=c;m.use_nodes=True
 bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=c;bs.inputs['Roughness'].default_value=.74
 return m
CYAN=material('FRONT_MARK',palette['FRONT_MARK'])
MATS={'A':material('RED | protagonist',palette['RED'])}
def link(o,c):
 for old in list(o.users_collection):old.objects.unlink(o)
 c.objects.link(o)
def cube(name,loc,dim,ma,c,bev=0):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.scale=dim
 bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);link(o,c);o.data.materials.append(ma)
 if bev:
  m=o.modifiers.new('Rounded block edges','BEVEL');m.width=bev;m.segments=3;o.modifiers.new('Weighted corner normals','WEIGHTED_NORMAL')
 return o
def sphere(name,loc,scale,ma,c):
 bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,radius=1,location=loc)
 o=bpy.context.object;o.name=name;o.scale=scale;link(o,c);o.data.materials.append(ma)
 for p in o.data.polygons:p.use_smooth=True
 return o
def character(role,label,c):
 scale=1.0
 # Latest supplied ten-part reference is the single proportion standard.
 T=.65;AL=.36;BW=CFG["torso_width"];SW=CFG["shoulder_pivot"];SD=.045;HW=HR
 arm=bpy.data.armatures.new(label+' | articulated ten part skeleton');rig=bpy.data.objects.new(label+' | RIG',arm);c.objects.link(rig);rig.show_in_front=True
 bpy.context.view_layer.objects.active=rig;rig.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
 rest={'torso':((0,0,0),(0,0,T),None),'head':((0,0,T),(0,0,T+HR),'torso')}
 for side,sg in [('L',1),('R',-1)]:
  rest['upper_arm.'+side]=((sg*SW,0,T-SD),(sg*SW,0,T-SD-AL),'torso');rest['forearm.'+side]=((sg*SW,0,T-SD-AL),(sg*SW,0,T-SD-2*AL),'upper_arm.'+side);rest['thigh.'+side]=((sg*.115,0,0),(sg*.115,0,-.43),'torso');rest['shin.'+side]=((sg*.115,0,-.43),(sg*.115,0,-.95),'thigh.'+side)
 for n,(a,b,pa) in rest.items():
  bo=arm.edit_bones.new(n);bo.head=Vector(a)*scale;bo.tail=Vector(b)*scale
  if pa:bo.parent=arm.edit_bones[pa]
  bo.use_connect=n=='head' or n.startswith(('forearm.','shin.'))
 bpy.ops.object.mode_set(mode='OBJECT');rig.select_set(False)
 def attach(o,bone,num):
  bpy.context.view_layer.update();mw=o.matrix_world.copy()
  for v in o.data.vertices:v.co=mw@v.co
  o.matrix_world=Matrix.Identity(4);gr=o.vertex_groups.new(name=bone);gr.add(list(range(len(o.data.vertices))),1,'REPLACE');mod=o.modifiers.new('Rigid skinning | editable bone','ARMATURE');mod.object=rig;o.parent=rig;o['segment_number']=num;o['bone']=bone;o['character']=role
  return o
 ma=MATS[role];body=attach(cube(label+' | 02 torso',(0,0,T*.5*scale),(BW*scale,.23*scale,T*scale),ma,c,.012*scale),'torso',2)
 # Chest stripe is a face in the same mesh, never an extra character part.
 ve=[tuple(v.co) for v in body.data.vertices];fa=[tuple(p.vertices) for p in body.data.polygons];ve.extend([(-.10*scale,-.1155*scale,(T-.24)*scale),(.10*scale,-.1155*scale,(T-.24)*scale),(.10*scale,-.1155*scale,(T-.18)*scale),(-.10*scale,-.1155*scale,(T-.18)*scale)]);fa.append(tuple(range(len(ve)-4,len(ve))));me=bpy.data.meshes.new(label+' | torso with integrated stripe');me.from_pydata(ve,[],fa);me.update();body.data=me;me.materials.append(ma);me.materials.append(CYAN);me.polygons[-1].material_index=1;body.vertex_groups.clear();body.vertex_groups.new(name='torso').add(list(range(len(ve))),1,'REPLACE')
 for side,sg,nums in [('L',1,[3,4,7,8]),('R',-1,[5,6,9,10])]:
  for num,bn,z,ln,w,dep in [(nums[0],'upper_arm',T-SD-AL*.5,AL,CFG['upper_arm_width'],.18),(nums[1],'forearm',T-SD-AL*1.5,AL,.14,.17),(nums[2],'thigh',-.215,.43,.19,.22),(nums[3],'shin',-.69,.52,.17,.20)]:
   x=sg*(SW if 'arm' in bn else .115);attach(cube(label+f' | {num:02d} '+bn+'.'+side,(x*scale,0,z*scale),(w*scale,dep*scale,ln*scale),ma,c,.01*scale),bn+'.'+side,num)
 head=attach(sphere(label+' | 01 head',(0,0,(T+HR)*scale),(HR*CFG["head_width_scale"]*scale,HR*CFG["head_width_scale"]*scale,HR*scale),ma,c),'head',1);head['shape']='rounded head | video calibrated width/height 0.90';head['radius']=HR*scale;head.data.materials.append(CYAN);head.data.update()
 for face in head.data.polygons:
  p=face.center
  if abs(p.z-(T+HR)*scale)<.037*scale and p.y<-.105*scale and abs(p.x)<HW*.83*scale:face.material_index=1
 for pb in rig.pose.bones:pb.rotation_mode='QUATERNION'
 rig['model']='Latest supplied reference: 10 connected rigid parts, rounded video-reference head, rectangular torso. Profile dimensions shared across actors; uniform actor height scale. See calibration_config.json.'
 rig['reference_head_diameter']=2*HR*CFG['head_width_scale']*scale;rig['reference_total_height_heads']=(.65+.95+2*HR)/(2*HR)
 return rig,scale,T,AL,SW,SD



s=bpy.context.scene;c=bpy.data.collections.new('APPROVED_TEN_PART');s.collection.children.link(c)
rig,*_=character('A','MANNEQUIN',c)
parts=[o for o in c.objects if o.type=='MESH']
assert len(parts)==10 and len(rig.data.bones)==10
bpy.context.view_layer.update()
measured={}
for o in parts:
 key=o['bone'];base=key.split('.')[0]
 bounds=[max(v.co[i] for v in o.data.vertices)-min(v.co[i] for v in o.data.vertices) for i in range(3)]
 expected=CFG['dimensions'][base]
 assert max(abs(a-b) for a,b in zip(bounds,expected))<.0006,(key,bounds,expected)
 group=o.vertex_groups.get(key);assert group is not None
 for v in o.data.vertices:assert abs(group.weight(v.index)-1)<1e-6
 measured[key]=bounds
for name in ['head','forearm.L','forearm.R','shin.L','shin.R']:
 bone=rig.data.bones[name];assert (bone.head_local-bone.parent.tail_local).length<1e-6
rig['proportion_profile']='approved-v5';rig['template_note']='Neutral base; no source animation. Uniform scale 1.0.'
for ob in bpy.context.selected_objects:ob.select_set(False)
rig.select_set(True);bpy.context.view_layer.objects.active=rig
for screen in bpy.data.screens:
 for area in screen.areas:
  if area.type=='VIEW_3D':
   sp=area.spaces.active;sp.region_3d.view_distance=4;sp.region_3d.view_location=(0,0,.065)
   sp.region_3d.view_rotation=Vector((0,-1,0)).to_track_quat('Z','Y');sp.region_3d.view_perspective='ORTHO'
   sp.shading.color_type='MATERIAL'
for n in ['model-profile.json','semantic-palette.json']:
 tx=bpy.data.texts.new(n);tx.write((root/'assets'/n).read_text(encoding='utf-8'))
tx=bpy.data.texts.new('Template usage');tx.write('Append the APPROVED_TEN_PART collection, including its armature. Front -Y, up +Z. Ten meshes. No source-video animation. Entire scene generated from the bundled create_mannequin.py.')
bpy.context.preferences.filepaths.save_version=0;out.parent.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out))
report={'blender_version':bpy.app.version_string,'meshes':len(parts),'bones':len(rig.data.bones),'normalized_dimensions':measured,'all_vertices_rigidly_bound':True,'connected_hinges_checked':['head','forearm.L','forearm.R','shin.L','shin.R'],'scope':'Template structure only; not source-video fidelity'}
out.with_suffix('.validation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('MANNEQUIN_CREATED',str(out),json.dumps(report),flush=True)
