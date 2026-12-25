"""Bundle the exported print meshes in a standalone, offline WebGL 2 viewer."""

from base64 import b64encode
import json
from pathlib import Path

import numpy as np
import trimesh

from hardware import hardware


OUT = Path(__file__).resolve().parents[1] / "build/water-case-v3.5"


def encoded(mesh, *, printable=True):
    """Indexed triangles in millimetres. Retain STL vertex precision."""
    if len(mesh.vertices) > 65535 or (printable and not mesh.is_volume):
        raise ValueError("Expected a closed mesh with 16-bit indices")
    return [
        b64encode(np.asarray(data, dtype).tobytes()).decode("ascii")
        for data, dtype in ((mesh.vertices, "<f4"), (mesh.faces, "<u2"))
    ]


V35 = dict(ear=16, flange=2.4, y_max=170.4, z_max=55.2, engraving_z=54.6,
           title="三件式控制盒")


def assemble(info, directory=OUT, view=V35):
    data = {}
    for key in ("01_base", "02_cover", "03_panel"):
        mesh = trimesh.load_mesh(directory / "print" / (key + ".stl"))
        x, y, z = mesh.vertices.T.copy()
        if key == "01_base":
            mesh.apply_translation([-view.get("ear_x", 0), -view["ear"], 0])
        elif key == "02_cover":
            mesh.vertices = np.column_stack(
                (x - view["flange"], view["y_max"] - y, view["z_max"] - z)
            )
        elif key == "03_panel":
            mesh.vertices = np.column_stack((x + 18, 2.6 + z, 42 - y))
        data[key] = encoded(mesh)
    if "plate" in info:
        from plates import placed_mesh

        plan = info["plate"]
        bed = plan["bed_mm"]
        data["bed"] = encoded(
            trimesh.creation.box(extents=(bed, bed, 2)).apply_translation([bed/2, bed/2, -1.05])
        )
        for part, x, y in plan["positions"]:
            mesh = placed_mesh(directory, part, x, y, plan["rotate_90"])
            data["bed_" + Path(part).stem] = encoded(mesh)
    # Show board bodies without wiring. The larger clearance checks stay in CAD.
    for key, name in (("gk", "03_GK21"), ("lv", "04_level")):
        board = info["boards"][name]
        box = trimesh.creation.box(extents=board["size_mm"])
        box.apply_translation((*board["centre_xy_mm"], board["bottom_z_mm"] + box.extents[2] / 2))
        data[key] = encoded(box)
    # Jacks, valve sockets and leads are illustrations, separate from print exports.
    accessories = {}
    sockets = hardware(
        device_female=tuple(info["device_female"]),
        magnetic=info["magnetic"],
        abc_wall_mm=info["abc_wall_mm"],
        xh_centres=info["xh"]["centres_mm"],
        xh_z=info["xh"]["z_mm"],
    )
    for key, (mesh, rgb) in sockets.items():
        data[key] = encoded(mesh, printable=False)
        accessories[key] = [float(v) for v in rgb]
    return data, accessories


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>WaterAE __VERSION__ · __TITLE__</title>
<style>
*{box-sizing:border-box}
:root{color:#16373b;font:15px/1.5 "Segoe UI","Microsoft YaHei",sans-serif;
  background:#f4f7f6;--sea:#006a67;--edge:#d8e2e1;--muted:#587274}
body{margin:auto;max-width:1680px;padding:0 clamp(12px,3vw,48px) 22px}
header,nav,.row,.tools,button{display:flex;align-items:center}
header{height:88px;gap:15px}
h1{font-size:21px;font-weight:650;letter-spacing:.02em;margin:0}
h1 em{font:600 .66em/1.2 Consolas,monospace;color:var(--sea);vertical-align:middle;letter-spacing:.03em}
header span{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--muted)}
svg{flex:none;display:block}
main{display:grid;grid-template-columns:minmax(0,1fr) 364px;min-height:610px;
  height:calc(100dvh - 110px);max-height:1080px;background:#fff;
  border:1px solid var(--edge);border-radius:22px;overflow:hidden}
section{position:relative;overflow:hidden;isolation:isolate;
  background:radial-gradient(ellipse at 47% 45%,#fafcfc 5%,#e5eeee 100%)}
section:before{content:"";position:absolute;inset:0;background:
  radial-gradient(circle,#52787930 .8px,transparent 1px) 0 0/20px 20px;
  mask-image:linear-gradient(110deg,#0007,transparent 45%,#0008)}
canvas{display:block;width:100%;height:100%;position:absolute;inset:0;
  touch-action:none;cursor:grab;outline-offset:-4px}
canvas:active{cursor:grabbing}
button{border:0;background:transparent;cursor:pointer;justify-content:center;
  color:inherit;font:inherit;font-weight:550;border-radius:9px;padding:8px 10px;
  min-height:38px;touch-action:manipulation}
button:hover{background:#dfecea}
button:disabled{opacity:.48;cursor:default;background:transparent}
button[aria-pressed=true]{background:var(--sea);color:#fff}
:focus-visible{outline:3px solid #cb651d;outline-offset:2px}
.tools{position:absolute;left:50%;bottom:17px;transform:translateX(-50%);
  gap:2px;background:#ffffffed;padding:4px;border:1px solid var(--edge);
  box-shadow:0 5px 14px #17383f10;border-radius:14px;white-space:nowrap}
.tools button{font-size:14px;padding:7px 13px}
.tools .sign{font:22px/1 Arial;width:37px;padding:0}
.tools i{width:1px;height:18px;background:var(--edge);margin:0 4px}
aside{padding:25px 22px;display:flex;flex-direction:column;gap:20px;
  border-left:1px solid var(--edge);overflow:auto}
.row{justify-content:space-between;gap:6px}
h2{margin:0 0 9px;font-size:15px}
nav{border-radius:12px;background:#eef3f2;padding:4px;gap:4px}
nav button{flex:1;white-space:nowrap}
nav button[hidden]{display:none}
#mode button{padding-inline:2px}
.dot{display:inline-block;width:9px;height:9px;border-radius:3px;background:#f08a40;margin-right:7px}
small,p{font-size:13px;color:var(--muted);margin:0}
#ports{margin-top:7px}
#ports button{width:100%;padding:6px 3px;border-radius:4px;border-bottom:1px solid #e6eeee;
  font-size:13px;gap:6px;justify-content:flex-start;text-align:left}
#ports b{min-width:46px;font:600 13px/1.3 Consolas,monospace}
#ports span{margin-left:auto;font-variant-numeric:tabular-nums;text-align:right}
#ports button:after{content:"›";color:var(--muted);font:16px Arial}
#ports button[aria-pressed=true]{color:var(--sea);background:#e3f3f0}
#spec{margin-top:9px;line-height:1.6;min-height:3.2em}
#focus[hidden]{display:none}
#focus{position:absolute;left:50%;top:12px;transform:translateX(-50%);padding:5px 12px;
  background:#fff;color:var(--sea);border:1px solid var(--edge);border-radius:20px;font-size:13px;white-space:nowrap}
label{display:flex;align-items:center;gap:7px;cursor:pointer;font-size:14px;font-weight:600}
input{accent-color:var(--sea);width:17px;height:17px;margin:0}
#limits{margin-top:8px;line-height:1.7}
.hint{margin-top:auto;font-size:12px}
#legend{position:absolute;inset:0;pointer-events:none;overflow:hidden}
#legend span{display:block;position:absolute;transform:translate(-50%,-100%);
  font:600 clamp(10px,1vw,14px)/1.4 Consolas,monospace;text-align:center;white-space:nowrap}
#legend span:after{content:"";display:block;width:1px;height:12px;
  margin:4px auto;background:#6d8c8c}

#status{position:absolute;left:50%;top:45%;transform:translate(-50%,-50%);
  background:#fff;padding:18px;border-radius:12px;width:min(280px,85%)}
@media(max-height:800px) and (min-width:761px){
  body{padding-bottom:16px}header{height:61px}main{height:calc(100dvh - 78px);min-height:576px}
  aside{padding:15px 20px;gap:12px}#ports button{padding:3px;min-height:32px}
  #ports,#spec{margin-top:5px}h2{margin-bottom:6px}#limits{margin-top:5px}
}
@media(max-width:760px){
  body{padding:0 9px 10px}header{height:53px;gap:8px}header svg{width:28px}
  header span{font-size:11px;text-align:right}h1{font-size:15px;white-space:nowrap}
  h1 .long{display:none}
  main{display:flex;flex-direction:column;min-height:564px;height:calc(100dvh - 63px);border-radius:16px}
  section{flex:1;min-height:224px}
  aside{padding:10px 12px;gap:8px;border-left:0;border-top:1px solid var(--edge)}
  aside>div>h2,.hint{display:none}
  .row h2{font-size:12px;margin:0}.row small{font-size:11px}
  nav{padding:3px}#ports{margin-top:2px}
  #ports button{padding:2px 3px;min-height:26px;font-size:12px;gap:5px}
  #ports b{font-size:12px;min-width:44px}
  #spec,#limits{font-size:11px;margin-top:4px;min-height:0}
  label,button{font-size:13px}button{padding:5px;min-height:30px}
  .tools{bottom:9px;padding:3px}.tools button{font-size:13px;padding:5px 9px}
  .tools .sign{width:34px}
}
@media(max-width:370px){
  header span{font-size:10px}aside{padding:8px}
  #ports button{font-size:11px}#ports b{font-size:11px;min-width:36px}
}
@media(max-width:760px) and (max-height:720px){
  header{height:45px}main{height:calc(100dvh - 55px)}
  aside{gap:5px;padding:7px 10px}
  #limits{display:none}aside:has(#envelopes:checked) #limits{display:block}
  #ports button{min-height:25px}
}
@media(max-width:950px){
  .tools button{padding:5px 8px;font-size:12px}
  .tools .sign{width:28px}
}
@media(max-width:370px){
  .tools button{padding:5px 5px;font-size:12px}
  .tools i{margin:0}
  .tools .sign{width:25px}
}
</style></head>
<body>
<header>
  <svg viewBox="0 0 40 40" width="40" aria-hidden="true">
    <rect width="40" height="40" rx="12" fill="#006a67"/>
    <path d="M12 13h16M8 20h24M12 27h16" stroke="#e7faf8" stroke-width="3.2" stroke-linecap="round"/>
  </svg>
  <h1>WaterAE <em>__VERSION__</em><span class="long"> · __TITLE__</span></h1><span>__SIZE__ mm</span>
</header>
<main>
<section>
  <canvas tabindex="0" aria-label="三维外壳、DC-099 母座、双阀 XH 卡位和三针磁吸座，拖动或方向键旋转，滚轮或双指缩放"></canvas>
  <div id="legend" aria-hidden="true"></div>
  <button id="focus" hidden></button>
  <div class="tools">
    <button id="bottom">看正面</button><button id="rear">线板背面</button><i></i>
    <button class="sign" id="less" aria-label="缩小">−</button>
    <button class="sign" id="more" aria-label="放大">+</button><i></i>
    <button id="reset">视角复位</button>
  </div>
  <div id="status" hidden role="alert"></div>
</section>
<aside>
  <div>
    <h2>装配视图</h2>
    <nav id="mode" aria-label="装配视图">
      <button value="plate" aria-pressed="false" hidden>排盘</button>
      <button value="open" aria-pressed="false">开盖</button>
      <button value="closed" aria-pressed="true">合盖</button>
      <button value="service" aria-pressed="false">线板</button>
      <button value="split" aria-pressed="false">分解</button>
      <button value="back" aria-pressed="false" hidden>背板</button>
    </nav>
  </div>
  <div id="printNote" hidden>
    <h2>单盘排布 · 256 × 256 mm</h2>
    <p>下方是底壳，左上是上盖，右上是线板。三件平放，按层打印。颜色用于区分零件，打印只需一种耗材。</p>
  </div>
  <div>
    <h2>外购件示意</h2>
    <nav id="equipment" aria-label="外购件示意">
      <button value="bare" aria-pressed="false">仅外壳</button>
      <button value="wired" aria-pressed="true">装母座</button>
      <button value="paired" aria-pressed="false">看配对</button>
    </nav>
  </div>
  <div>
    <div class="row"><h2><i class="dot"></i>六路接口</h2><small id="caption"></small></div>
    <div id="ports"></div>
    <p id="spec"></p>
  </div>
  <div>
    <label><input id="envelopes" type="checkbox">显示两块电路板的外形</label>
    <p id="limits">工科板 __GK_SIZE__ mm（实测，不含线）。<br>12 V 水位板 __LEVEL_SIZE__ mm（卖家标注）。</p>
  </div>
  <p class="hint">点击接口行看细节 · 拖动旋转 · 滚轮缩放</p>
</aside>
</main>
<script>
"use strict";
const $ = s=>document.querySelector(s);
const canvas=$("canvas"), gl=canvas.getContext("webgl2",{antialias:true,alpha:true});
const geometry=__MESHES__, accessories=__ACCESSORIES__, info=__INFO__;
const ids=info.ports;
const names=["电源输入","补水泵","排水泵","排水 / 内循环","补水 / 浇花","液位探针"]
  .map((name,i)=>i<5?name+" · "+info.legends[i].replace("V"," V"):name);
const centers=[...info.wire_centres_x,info.magnetic.x];
const heights=[...info.wire_centres_z,info.magnetic.z];
const device=["dc1","dc2","dc3","xh1","xh2","abc"], mates=["mate1","mate2","mate3",null,null,"magmate"];
const vertex=`#version 300 es
layout(location=0) in vec3 point;
uniform mat3 rotate;
uniform vec3 shift, origin, scale;
out vec3 view, local;
void main(){
  local=point;
  view=rotate*(point+shift)-origin;
  gl_Position=vec4(view*scale,1.);
}`;
// Sample a small screen-space neighbourhood to shade inside corners and joins.
const fragment=`#version 300 es
precision highp float;
uniform vec3 color;
uniform float unit;
uniform int part;
uniform highp sampler2D depths;
in vec3 view, local;
out vec4 result;
void main(){
  vec3 n=normalize(cross(dFdx(view),dFdy(view)));
  vec3 light=normalize(vec3(-.46,.72,.62));
  float diffuse=.73+.32*dot(n,light)+.12*max(0.,n.z);
  float spec=pow(max(0.,dot(n,normalize(light+vec3(0,0,1)))),30.);
  vec3 base=color;
  // Shade the interior seen through the three openings in the ABC detail.
  if(part==6 && local.z>-.1){
    vec2 dist=abs(fract(local.xy/16.+.5)-.5)/max(fwidth(local.xy/16.),vec2(.0001));
    base+=vec3(.15)*(1.-smoothstep(.1,.9,min(dist.x,dist.y)));
  }
  if(part==5 && local.y>4.01)base*=.30;
  if(part==1 && abs(local.z-__MARK_Z__)<.015) base*=.36;
  if(part==4 && abs(local.y-3.20)<.01 && n.z>.06) {
    base=distance(local.xz,vec2(34.,31.))<10.?vec3(.70,.07,.04):vec3(.14,.16,.17);
  }
  if(part==3) {
    vec3 refl=reflect(vec3(0.,0.,-1.),n);
    float band=pow(max(0.,1.-abs(dot(refl,normalize(vec3(.83,.42,-.28))))),5.);
    float side=pow(max(0.,1.-abs(dot(refl,normalize(vec3(.25,-.94,.57))))),3.);
    diffuse=.51+.34*dot(n,light)+.15*max(0.,n.z)+.24*band+.20*side;
    if(abs(local.y-.3)<.01){
      // Brushed radial finish on the three knurled face rings.
      vec2 radial=vec2(mod(local.x-22.,24.)-12.,local.z-31.);
      float angle=atan(radial.y,radial.x);
      diffuse*=.87+.17*cos(2.*angle+.7)+.07*cos(6.*angle+.4);
    }
    spec*=2.5;
  }
  float shade=0.;
  vec2 resolution=vec2(textureSize(depths,0));
  for(int i=0;i<12;i++){
    float a=float(i)*2.4+fract(.067*gl_FragCoord.x+.773*gl_FragCoord.y)*3.;
    vec2 stepPx=round(vec2(cos(a),sin(a))*(1.+.42*float(i)*unit));
    float depth=texture(depths,(gl_FragCoord.xy+stepPx)/resolution).r;
    vec3 d=vec3(stepPx/unit,(gl_FragCoord.z-depth)*1200.);
    shade+=max(0.,dot(normalize(d),n)-.045)/(1.+.025*dot(d,d));
  }
  vec3 rgb=(base*diffuse+.065*spec)*(1.-min(.43,shade*.12));
  float opacity=part==2?.57:1.;
  result=vec4(rgb*opacity,opacity);
}`;
function program(fs){
  const p=gl.createProgram();
  function attach(type,code){
    const s=gl.createShader(type); gl.shaderSource(s,code); gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(p,s);
  }
  attach(gl.VERTEX_SHADER,vertex); attach(gl.FRAGMENT_SHADER,fs); gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
  return p;
}
function decode(s,Type){return new Type(Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer)}
function upload([positions,faces]){
  const vao=gl.createVertexArray(); gl.bindVertexArray(vao);
  function buffer(target,data){
    gl.bindBuffer(target,gl.createBuffer()); gl.bufferData(target,data,gl.STATIC_DRAW);
  }
  const vertices=decode(positions,Float32Array), indices=decode(faces,Uint16Array);
  buffer(gl.ARRAY_BUFFER,vertices); gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);
  buffer(gl.ELEMENT_ARRAY_BUFFER,indices);
  const bounds=[[],[],[]];
  for(let i=0;i<3;i++){
    const coords=vertices.filter((_,j)=>j%3===i);
    bounds[i]=[Math.min(...coords),Math.max(...coords)];
  }
  const corners=[];
  for(const x of bounds[0])for(const y of bounds[1])for(const z of bounds[2])corners.push([x,y,z]);
  return {vao,count:indices.length,corners};
}
function start(){
  const depth=program("#version 300 es\nprecision highp float;void main(){}");
  const surface=program(fragment);
  const meshes=Object.fromEntries(Object.entries(geometry).map(([k,v])=>[k,upload(v)]));
  const fb=gl.createFramebuffer(), texture=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,texture);
  for(const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,p,gl.NEAREST);
  for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,p,gl.CLAMP_TO_EDGE);
  gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE);
  gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
  const rearSkin=info.rear_skin_mm;
  $('#mode button[value="back"]').hidden=!rearSkin;
  $('#mode button[value="plate"]').hidden=!info.plate;
  let mode=info.plate?"plate":rearSkin?"open":"closed",equipment="wired",focus=-1,yaw,tilt,zoom,frame;
  const valveFocus=()=>focus===3||focus===4;
  const extra=Object.entries(accessories).map(([name,color])=>({name,color,group:name.split("_")[0]}));
  const detached=()=>mode==="service";
  const shell=[.23,.35,.365], lid=[.9,.93,.93], plate=[.97,.53,.20];
  function draw(){
    const w=canvas.width,h=canvas.height,ratio=w/canvas.clientWidth;
    const parts=[], split=mode==="split",service=mode==="service";
    function add(name,color,x=0,y=0,z=0,material=0){
      parts.push({...meshes[name],name,color,shift:[x,y,z],material});
    }
    if(mode==="plate"){
      add("bed",[.18,.23,.26],0,0,0,6);
      add("bed_01_base",[.18,.54,.54]);
      add("bed_02_cover",lid);
      add("bed_03_panel",plate);
    }else{
      // The XH keeper is integral to the cover. The panel retains the five
      // DC/XH sockets, while the magnetic connector stays with the base.
      if(!service)add("01_base",shell,0,0,0,focus===5&&equipment==="bare"?5:0);
      if(mode==="closed"||mode==="back"||split)add("02_cover",lid,0,0,split?195:0,1);
      const shiftY=split?-83:0;
      add("03_panel",plate,0,shiftY,0,4);
      if(equipment!=="bare")for(const item of extra){
        const fixed=item.group==="abc"||item.group==="magmate";
        if(service&&fixed)continue;
        if(equipment!=="paired"&&mates.includes(item.group))continue;
        const material=/_(nickel|chrome|silver|steel|gold)$/.test(item.name)?3:0;
        add(item.name,item.color,0,fixed?0:shiftY,0,material);
      }
      if($("#envelopes").checked&&mode!=="closed"&&!service){
        add("gk",[.01,.59,.50],0,0,0,2);
        add("lv",[.04,.45,.59],0,0,0,2);
      }
    }
    const c=Math.cos(yaw),s=Math.sin(yaw),a=Math.cos(tilt),b=Math.sin(tilt);
    const rotation=[c,b*s,-a*s, 0,a,b, s,-b*c,a*c];
    const xs=[],ys=[];
    function project(x,y,z){xs.push(c*x+s*z);ys.push(b*s*x+a*y-b*c*z)}
    for(const p of parts){
      if(focus>=0){
        const group=p.name.split("_")[0];
        if(group!==device[focus]&&group!==mates[focus])continue;
      }
      for(const [x,y,z] of p.corners){
        // Frame the housing and the seating detail, not the shortened tails.
        const depth=(valveFocus()||focus===5)&&tilt<0?Math.min(8.4,y):y;
        project(x+p.shift[0],depth+p.shift[1],z+p.shift[2]);
      }
    }
    // A small window includes the surrounding mounting wall in detail views.
    if(focus>=0){
      const z=heights[focus];
      const radius=focus===5?mag.trial_flange[0]/2+4:valveFocus()?10:15;
      const halfHeight=focus===5?10:14;
      for(const x of [centers[focus]-radius,centers[focus]+radius])
        for(const h of valveFocus()?[z-18,z+7]:[z-halfHeight,z+halfHeight])
          for(const y of [-5,7])project(x,y,h);
    }
    const dx=Math.max(...xs)-Math.min(...xs),dy=Math.max(...ys)-Math.min(...ys);
    const endOn=mode!=="plate"&&focus<0&&yaw===0&&tilt===-Math.PI/2;
    const top=focus>=0?54:endOn?38:0;
    const unit=.89*Math.min(w/dx,(h-(59+top)*ratio)/dy)*zoom;
    const origin=[Math.min(...xs)+dx/2,Math.min(...ys)+dy/2+(top/2-24)*ratio/unit,0];
    const legend=$("#legend");
    legend.hidden=!endOn || unit/ratio<1.25 || zoom>1.1;
    if(!legend.hidden){
      for(const [i,tag] of Array.from(legend.children).entries()){
        tag.style.display=service&&i===5?"none":"block";
        tag.style.left=(w/2+(centers[i]-origin[0])*unit)/ratio+"px";
        tag.style.top=(h/2-(Math.max(...ys)-origin[1])*unit)/ratio+"px";
      }
    }
    for(const p of [depth,surface]){
      gl.bindFramebuffer(gl.FRAMEBUFFER,p===depth?fb:null);
      gl.useProgram(p); gl.clear(gl.DEPTH_BUFFER_BIT|gl.COLOR_BUFFER_BIT);
      const loc=name=>gl.getUniformLocation(p,name);
      gl.uniformMatrix3fv(loc("rotate"),false,rotation);
      gl.uniform3fv(loc("origin"),origin);gl.uniform3f(loc("scale"),2*unit/w,2*unit/h,-1/600);
      gl.uniform1f(loc("unit"),unit);
      for(const item of parts){
        if(item.material===2){
          if(p===depth)continue;
          gl.enable(gl.BLEND);
        }
        gl.uniform3fv(loc("shift"),item.shift);gl.uniform3fv(loc("color"),item.color);
        gl.uniform1i(loc("part"),item.material);gl.bindVertexArray(item.vao);
        gl.drawElements(gl.TRIANGLES,item.count,gl.UNSIGNED_SHORT,0);
      }
      gl.disable(gl.BLEND);
    }
    frame=0;
  }
  function repaint(){if(!frame)frame=requestAnimationFrame(draw)}
  function resize(){
    const r=Math.min(2,devicePixelRatio);
    canvas.width=Math.round(canvas.clientWidth*r);canvas.height=Math.round(canvas.clientHeight*r);
    gl.viewport(0,0,canvas.width,canvas.height);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,canvas.width,canvas.height,0,
                  gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
    gl.bindFramebuffer(gl.FRAMEBUFFER,fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,texture,0);
    gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE);
    repaint();
  }
  function press(group,value){
    for(const b of group.children)b.setAttribute("aria-pressed",b.value===value);
  }
  const mag=info.magnetic,win=mag.window.join(" × "),pitch=mag.spacing.join("–");
  const portButtons=ids.map((id,i)=>{
    const tag=document.createElement("span");tag.textContent=id;$("#legend").append(tag);
    const b=document.createElement("button");
    b.title="查看"+names[i]+"细节";
    b.onclick=()=>{
      if(mode==="plate"||(detached()&&i===5)||mode==="split"||mode==="back")setMode("open");
      if(focus===i){reset();return}
      inspect(i,detached()&&tilt>0);
    };
    $("#ports").append(b);
    return b;
  });
  function syncAngle(){
    $("#bottom").setAttribute("aria-pressed",focus<0&&yaw===0&&tilt===(mode==="plate"?0:-Math.PI/2));
    $("#rear").setAttribute("aria-pressed",mode==="plate"?yaw===0&&tilt===-1.25:detached()&&tilt>0&&yaw>=2.8&&yaw<=3.5);
  }
  function sync(){
    const printing=mode==="plate";
    $("#printNote").hidden=!printing;
    $("#equipment").parentElement.hidden=printing;
    $("#bottom").textContent=printing?"俯视排盘":"看正面";
    $("#rear").textContent=printing?"侧看排盘":"线板背面";
    const view=printing?"bare":equipment;
    press($("#mode"),mode);press($("#equipment"),view);
    $("#envelopes").parentElement.parentElement.hidden=printing||detached()||mode==="back";
    syncAngle();
    $("#focus").hidden=focus<0;
    if(focus>=0)$("#focus").textContent=ids[focus]+" · "+names[focus]+"　×";
    $("#caption").textContent=view==="bare"?"安装孔 / 开窗 · mm":
      view==="paired"?"盒端 → 对端":"盒端 · 安装示意";
    portButtons.forEach((b,i)=>{
      let end;
      if(i===5&&detached())end="查看下板";
      else if(view==="bare")end=i<3?"Ø "+info.bores[i]:i<5?info.xh.window_mm.join(" × "):win;
      else if(i<3)end=view==="paired"?"DC5521 母 → 公":"DC-099 母座";
      else if(i<5)end="XH2.54 2P 母座";
      else end=view==="paired"?"平触点 → 弹针":"下板磁吸座 · 3P";
      b.innerHTML="<b>"+ids[i]+"</b>"+names[i]+"<span>"+end+"</span>";
      b.setAttribute("aria-pressed",i===focus);
    });
    $("#spec").textContent=focus===5?
      "耳孔距约 "+mag.nominal_pitch+" mm，孔径约 "+mag.ear_hole_estimate+" mm。下板开窗 "+win+" mm，槽宽 "+mag.slot_d+" mm，孔距 "+pitch+" mm。"+
      "厚度暂按背部高 "+mag.trial_back[1]+" mm 预览，外形和螺丝为示意。":
      valveFocus()?"XH 卡槽宽 × 深 "+info.xh.wing_slot_width_depth_mm.join(" × ")+" mm。母头侧翼落在线板槽内，由上板一体压条限位。线色仅示意。":
      focus>=0?"DC 母座从线板正面装入，螺母在背面。安装孔暂按 Ø"+info.bores[focus]+" mm，请核对实物螺纹和法兰。":
      printing&&info.engraving_backing_mm?"背板、侧壁、上盖和盖沿均为 2 mm。V3.8 和 V3.9 的线板可继续使用。":
      printing&&info.screw_pad_mm?"背板、侧壁和上盖均为 "+rearSkin+" mm。已有 V3.8 线板可直接沿用。":
      mode==="closed"&&info.screw_pad_mm?"上盖厚 "+info.face_mm+" mm，盖沿厚 "+info.skirt_mm+" mm。四角承压处厚 "+info.screw_pad_mm+" mm，使用四颗 Ø3 × 12 mm 塑料用盘头自攻螺丝。":
      mode==="open"&&info.screw_pad_mm?"底壳侧壁厚 "+info.wall_mm+" mm，背板厚 "+rearSkin+" mm。五处扎带从盒内侧穿入，挂耳孔距 214 × 80 mm。":
      printing?"三件按原尺寸平放，线板转 90°。点击接口可看装配细节。":
      mode==="split"&&info.engraving_backing_mm?"上盖刻字背面局部加厚 0.30 mm，字槽底部保留至少 2 mm。底壳板座高 2.75 mm，搭配 6 mm 隔柱。":
      mode==="back"?"背板与下壳一体打印，连续厚度 "+rearSkin+" mm。四个长孔都在外侧挂耳上。":
      mode==="open"&&rearSkin?"一体背板厚 "+rearSkin+" mm。四条安装带支撑两块电路板，接口后方的五个扎带座从侧面穿带。":
      mode==="split"?"深绿色为下板，白色为上板，橙色为线板。压条与上板一体成形。":
      detached()?"线板上有三个 DC 孔和两个 XH 卡位。点「线板背面」看过线位置。ABC 磁吸座固定在下板。":
      view==="paired"?"仅演示 DC 和磁吸配对。两只 XH 母头配套的阀侧公头需按实物核对。":
      mode==="open"?"上板与压条一起取下，线板留在下板导轨内。勾选下方选项可查看两块电路板的位置。":
      "合盖时，上板的一体压条固定两只 XH 母头。电源只接 DC IN，红圈为填色示意。";
  }
  function inspect(i,back=false){
    focus=i;zoom=1;
    yaw=back?Math.PI-.06:0;
    if(back)tilt=equipment==="bare"?Math.PI/2:1.19;
    // A slight tilt exposes the slot walls against the same-coloured rear wall.
    else if(equipment==="bare")tilt=i===5?-1.45:-Math.PI/2;
    else if(equipment==="paired"&&mates[i])tilt=i===5?-.23:-.38;
    else if(valveFocus()){tilt=-1.22;yaw=.16}
    else tilt=i===5?-1.29:-1.38;
    sync();repaint();
  }
  function reset(){
    focus=-1;
    yaw=mode==="service"?0:mode==="split"?.82:equipment==="paired"?.1:.17;
    tilt=mode==="split"?-.56:equipment==="paired"?-.48:mode==="service"?-Math.PI/2:mode==="open"?-.68:-.94;
    if(mode==="plate"){yaw=.11;tilt=-.49}
    if(mode==="back"){yaw=Math.PI-.16;tilt=-.43}
    zoom=1;sync();repaint();
  }
  function setMode(value){
    mode=value;
    if(mode!=="open"&&mode!=="split")$("#envelopes").checked=false;
    reset();
  }
  for(const b of $("#mode").children)b.onclick=()=>setMode(b.value);
  for(const b of $("#equipment").children)b.onclick=()=>{
    const back=detached()&&tilt>0;
    equipment=b.value;
    if(focus>=0)inspect(focus,back&&equipment!=="paired");
    else if(back&&equipment!=="paired"){sync();repaint()}
    else if(equipment!=="paired"&&yaw===0&&tilt===-Math.PI/2){sync();repaint()}
    else reset();
  };
  $("#envelopes").onchange=()=>mode==="closed"?setMode("open"):repaint();
  $("#reset").onclick=$("#focus").onclick=reset;
  $("#bottom").onclick=()=>{
    if(mode==="plate"){yaw=0;tilt=0;zoom=1;sync();repaint();return}
    if(equipment==="paired")equipment="wired";
    if(mode==="split"||mode==="back"){$("#envelopes").checked=false;mode="closed"}
    focus=-1;yaw=0;tilt=-Math.PI/2;zoom=1;sync();repaint();
  };
  $("#rear").onclick=()=>{
    if(mode==="plate"){yaw=0;tilt=-1.25;zoom=1;sync();repaint();return}
    if(equipment==="paired")equipment="wired";
    mode="service";
    $("#envelopes").checked=false;
    if(focus>=0&&focus<5){inspect(focus,true);return}
    focus=-1;yaw=Math.PI-.12;tilt=equipment==="bare"?Math.PI/2:1.18;
    zoom=1;sync();repaint();
  };
  function magnify(f){zoom=Math.max(.55,Math.min(5,zoom*f));repaint()}
  $("#less").onclick=()=>magnify(.8);$("#more").onclick=()=>magnify(1.25);
  canvas.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.0015))};
  const points=new Map();
  function distance(){
    const [[x,y],[u,v]]=points.values();return Math.max(1,Math.hypot(x-u,y-v));
  }
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId);points.set(e.pointerId,[e.clientX,e.clientY]);
  };
  canvas.onpointermove=e=>{
    if(!points.has(e.pointerId))return;
    const [x,y]=points.get(e.pointerId),old=points.size===2?distance():0;
    points.set(e.pointerId,[e.clientX,e.clientY]);
    if(old)magnify(distance()/old);
    if(points.size===1){yaw+=(e.clientX-x)*.009;tilt+=(e.clientY-y)*.009;syncAngle();repaint()}
  };
  canvas.onlostpointercapture=canvas.onpointercancel=canvas.onpointerup=e=>points.delete(e.pointerId);
  canvas.onkeydown=e=>{
    if(!["ArrowUp","ArrowDown","ArrowLeft","ArrowRight"].includes(e.key))return;
    e.preventDefault();
    yaw+=.12*((e.key==="ArrowRight")-(e.key==="ArrowLeft"));
    tilt+=.12*((e.key==="ArrowDown")-(e.key==="ArrowUp"));syncAngle();repaint();
  };
  reset();resize();new ResizeObserver(resize).observe(canvas);
}
try{
  if(!gl)throw Error("WebGL 2 unavailable");
  start();
}catch(e){
  $("#status").hidden=false;
  $("#status").textContent="无法载入三维模型，请使用启用 WebGL 2 的浏览器打开。";
  console.error(e);
}
</script>
</body></html>"""


def render(directory=OUT):
    checks = json.loads((directory / "checks.json").read_text(encoding="utf-8"))
    info = {
        key: checks[key]
        for key in (
            "device_female",
            "bores",
            "magnetic",
            "abc_wall_mm",
            "wire_centres_x",
            "wire_centres_z",
            "ports",
            "legends",
            "boards",
            "xh",
        )
    }
    info["rear_skin_mm"] = checks.get("rear_skin_mm")
    if "screw_pad_mm" in checks:
        for key in ("screw_pad_mm", "face_mm", "wall_mm", "skirt_mm"):
            info[key] = checks[key]
    if "engraving_backing_mm" in checks:
        info["engraving_backing_mm"] = checks["engraving_backing_mm"]
    if "plate" in checks:
        info["plate"] = checks["plate"]
    view = checks.get("view", V35)
    size = checks.get("size_mm", (204.8, 200, 55.2))
    geometry, accessories = assemble(info, directory, view)
    page = (
        PAGE.replace("__MESHES__", json.dumps(geometry))
        .replace("__ACCESSORIES__", json.dumps(accessories))
        .replace("__GK_SIZE__", " × ".join(map(str, info["boards"]["03_GK21"]["size_mm"])))
        .replace("__LEVEL_SIZE__", " × ".join(map(str, info["boards"]["04_level"]["size_mm"])))
        .replace("__INFO__", json.dumps(info))
        .replace("__VERSION__", checks["version"].removeprefix("WaterAE "))
        .replace("__TITLE__", view["title"])
        .replace("__MARK_Z__", f'{view["engraving_z"]:.3f}')
        .replace("__SIZE__", " × ".join(f"{d:g}" for d in size))
    )
    (directory / "viewer.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    render()
