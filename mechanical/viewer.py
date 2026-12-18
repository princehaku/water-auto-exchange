"""Bundle the exported print meshes in a standalone, offline WebGL 2 viewer."""
from base64 import b64encode
import json
from pathlib import Path

import numpy as np
import trimesh


OUT = Path(__file__).resolve().parents[1] / "build/water-case-v1"


def encoded(mesh):
    """Indexed triangles in millimetres. Retain STL vertex precision."""
    if len(mesh.vertices) > 65535 or not mesh.is_volume:
        raise ValueError("Expected a closed mesh with 16-bit indices")
    return [b64encode(np.asarray(data, dtype).tobytes()).decode("ascii")
            for data, dtype in ((mesh.vertices, "<f4"), (mesh.faces, "<u2"))]


def assemble():
    data = {}
    paths = sorted((OUT/"print").glob("*.stl")) + sorted((OUT/"optional").glob("*.stl"))
    for path in paths:
        mesh = trimesh.load_mesh(path)
        key = path.stem
        x, y, z = mesh.vertices.T.copy()
        if key == "01_base":
            mesh.apply_translation([0, -16, 0])
        elif key == "02_cover":
            mesh.vertices = np.column_stack((x-2.4, 170.4-y, 55.2-z))
        elif key in ("03_GK21", "04_level"):
            mesh.apply_translation([7 if key == "03_GK21" else 123, 29, 9.2])
        elif key.startswith("05_"):
            name = key[3:8]
            mesh.vertices = np.column_stack((x+18, 6.6-z, 3.2+y))
            data[name+"_rear"] = encoded(mesh)
            mesh.vertices = np.column_stack((x+18, 2.6+z, 51.6-y))
            key = name+"_front"
        else:
            continue
        data[key] = encoded(mesh)
    # These translucent boxes represent only the tested clearance envelopes.
    for key, x, w in (("gk", 59, 96), ("lv", 158, 62)):
        box = trimesh.creation.box(extents=(w, 100, 30.8))
        box.apply_translation((x, 90, 33.6))
        data[key] = encoded(box)
    return data


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GK21 · 自动换水控制盒</title>
<style>
*{box-sizing:border-box}
:root{color:#16373b;font:15px/1.5 "Segoe UI","Microsoft YaHei",sans-serif;
  background:#f4f7f6;--sea:#006a67;--edge:#d8e2e1;--muted:#587274}
body{margin:auto;max-width:1680px;padding:0 clamp(12px,3vw,48px) 22px}
header,nav,.row,.tools,button{display:flex;align-items:center}
header{height:88px;gap:15px}
h1{font-size:21px;font-weight:650;letter-spacing:.02em;margin:0}
header span{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--muted)}
svg{flex:none;display:block}
main{display:grid;grid-template-columns:minmax(0,1fr) 310px;min-height:570px;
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
button[aria-pressed=true]{background:var(--sea);color:#fff}
:focus-visible{outline:3px solid #cb651d;outline-offset:2px}
.tools{position:absolute;left:50%;bottom:17px;transform:translateX(-50%);
  gap:2px;background:#ffffffed;padding:4px;border:1px solid var(--edge);
  box-shadow:0 5px 14px #17383f10;border-radius:14px;white-space:nowrap}
.tools button{font-size:14px;padding:7px 13px}
.tools .sign{font:22px/1 Arial;width:37px;padding:0}
.tools i{width:1px;height:18px;background:var(--edge);margin:0 4px}
aside{padding:29px 24px;display:flex;flex-direction:column;gap:24px;
  border-left:1px solid var(--edge)}
.row{justify-content:space-between;gap:6px}
h2{margin:0 0 10px;font-size:15px}
nav{border-radius:12px;background:#eef3f2;padding:4px;gap:4px}
nav button{flex:1}
.dot{display:inline-block;width:9px;height:9px;border-radius:3px;background:#f08a40;margin-right:7px}
small,p{font-size:13px;color:var(--muted);margin:0}
#ports{margin:11px 0 0;display:grid}
#ports>div{display:flex;align-items:center;border-bottom:1px solid #ecf1f0;
  gap:4px;padding:8px 0;font-size:13px}
#ports b{min-width:56px;font:600 13px/1.3 Consolas,monospace}
#ports span{margin-left:auto;font-variant-numeric:tabular-nums}
.sealed{color:#748888}
label{display:flex;align-items:center;gap:7px;cursor:pointer;font-size:14px;font-weight:600}
input{accent-color:var(--sea);width:17px;height:17px;margin:0}
#limits{margin-top:8px;line-height:1.7}
.hint{margin-top:auto;font-size:12px}
#legend{position:absolute;inset:0;pointer-events:none;overflow:hidden}
#legend span{display:block;position:absolute;transform:translate(-50%,-100%);
  font:600 clamp(10px,1vw,14px)/1.4 Consolas,monospace;text-align:center}
#legend span:after{content:"";display:block;width:1px;height:12px;
  margin:4px auto;background:#6d8c8c}
#status{position:absolute;left:50%;top:45%;transform:translate(-50%,-50%);
  background:#fff;padding:18px;border-radius:12px;width:min(280px,85%)}
@media(max-height:750px) and (min-width:761px){
  body{padding-bottom:16px}header{height:61px}main{height:calc(100dvh - 78px);min-height:505px}
  aside{padding:19px 22px;gap:14px}#ports>div{padding:5px 0}
  #ports{margin-top:6px}h2{margin-bottom:6px}#limits{margin-top:5px}
}
@media(max-width:760px){
  body{padding:0 9px 10px}header{height:59px;gap:9px}header svg{width:29px}
  header span{font-size:11px;text-align:right}h1{font-size:15px}
  main{display:flex;flex-direction:column;min-height:538px;height:calc(100dvh - 70px);border-radius:16px}
  section{flex:1}aside{padding:13px;gap:11px;border-left:0;border-top:1px solid var(--edge)}
  aside>div>h2,.row,.hint{display:none}
  #ports{grid-template-columns:1fr 1fr;column-gap:18px;margin-top:6px}
  #ports>div{padding:4px 0;font-size:12px}#ports b{font-size:12px;min-width:39px}
  #limits{font-size:11px;margin-top:4px}#limits br{display:none}
  label,button{font-size:13px}button{padding:6px;min-height:32px}
  .tools{bottom:10px;padding:3px}.tools button{font-size:13px;padding:5px 9px}
  .tools .sign{width:34px}
}
@media(max-width:370px){
  header span{font-size:10px}#ports{column-gap:9px}aside{padding:10px}
  #ports>div{font-size:11px}#ports b{font-size:11px;min-width:35px}
}
</style></head>
<body>
<header>
  <svg viewBox="0 0 40 40" width="40" aria-hidden="true">
    <rect width="40" height="40" rx="12" fill="#006a67"/>
    <path d="M12 13h16M8 20h24M12 27h16" stroke="#e7faf8" stroke-width="3.2" stroke-linecap="round"/>
  </svg>
  <h1>GK21 自动换水控制盒</h1><span>204.8 × 200 × 55.2 mm</span>
</header>
<main>
<section>
  <canvas tabindex="0" aria-label="三维外壳，拖动或方向键旋转，滚轮或双指缩放"></canvas>
  <div id="legend" aria-hidden="true"></div>
  <div class="tools">
    <button id="bottom">看出线口</button><i></i>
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
      <button value="open" aria-pressed="true">开盖</button>
      <button value="closed" aria-pressed="false">合盖</button>
      <button value="split" aria-pressed="false">分解</button>
    </nav>
  </div>
  <div>
    <div class="row"><h2><i class="dot"></i>出线板</h2><h2><small>孔径 · mm</small></h2></div>
    <nav id="version" aria-label="出线板孔数">
      <button value="4port" aria-pressed="true">四孔</button>
      <button value="6port" aria-pressed="false">六孔</button>
    </nav>
    <div id="ports"></div>
  </div>
  <div>
    <label><input id="envelopes" type="checkbox">显示估算板位</label>
    <p id="limits">左侧主板 96 × 100，右侧液位板 62 × 100。<br>均预留 30.8 mm 高，含接头，待实测。</p>
  </div>
  <p class="hint">拖动旋转 · 滚轮或双指缩放</p>
</aside>
</main>
<script>
"use strict";
const $ = s=>document.querySelector(s);
const canvas=$("canvas"), gl=canvas.getContext("webgl2",{antialias:true,alpha:true});
const geometry=__MESHES__, sizes=__DIAMETERS__;
const labels=["ANT 天线","USB 调试","DC 电源","FILL 补水","DRAIN 排水","ABC 探针"];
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
  if(part==1 && local.z>54.5 && local.z<54.61) base*=.36;
  float shade=0.;
  vec2 resolution=vec2(textureSize(depths,0));
  for(int i=0;i<12;i++){
    float a=float(i)*2.4;
    vec2 stepPx=round(vec2(cos(a),sin(a))*(1.+.55*float(i)*unit));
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
  let mode="open",version="4port",yaw,tilt,zoom,frame;
  const shell=[.23,.35,.365], lid=[.9,.93,.93], plate=[.97,.53,.20];
  function draw(){
    const w=canvas.width,h=canvas.height,ratio=w/canvas.clientWidth;
    const parts=[], split=mode==="split";
    function add(name,color,x=0,y=0,z=0,material=0){
      parts.push({...meshes[name],color,shift:[x,y,z],material});
    }
    add("01_base",shell);
    if(mode!=="open")add("02_cover",lid,0,0,split?245:0,1);
    add("03_GK21",[.52,.72,.72],0,0,split?78:0);
    add("04_level",[.69,.81,.81],0,0,split?78:0);
    add(version+"_rear",plate,0,split?-40:0,0);
    add(version+"_front",plate,0,split?-40:0,split?63:0);
    if($("#envelopes").checked&&mode!=="closed"){
      add("gk",[.01,.59,.50],0,0,split?96:0,2);
      add("lv",[.04,.45,.59],0,0,split?96:0,2);
    }
    const c=Math.cos(yaw),s=Math.sin(yaw),a=Math.cos(tilt),b=Math.sin(tilt);
    const rotation=[c,b*s,-a*s, 0,a,b, s,-b*c,a*c];
    const xs=[],ys=[];
    for(const p of parts)for(const v of p.corners){
      const [x,y,z]=v.map((x,i)=>x+p.shift[i]);
      xs.push(c*x+s*z); ys.push(b*s*x+a*y-b*c*z);
    }
    const dx=Math.max(...xs)-Math.min(...xs),dy=Math.max(...ys)-Math.min(...ys);
    const unit=Math.min(.88*w/dx,.89*(h-59*ratio)/dy)*zoom;
    const origin=[Math.min(...xs)+dx/2,Math.min(...ys)+dy/2-24*ratio/unit,0];
    const legend=$("#legend");
    legend.hidden=yaw!==0 || tilt!==-Math.PI/2 || unit/ratio<1.16;
    if(!legend.hidden){
      for(const [i,tag] of Array.from(legend.children).entries()){
        tag.style.left=(w/2+(30+28*i-origin[0])*unit)/ratio+"px";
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
  function reset(){
    yaw=mode==="split"?.98:.43;
    tilt=mode==="split"?-.26:-.44;zoom=1;repaint();
  }
  function setMode(value){
    mode=value;press($("#mode"),mode);
    if(mode==="closed")$("#envelopes").checked=false;
    reset();
  }
  function setVersion(value){
    version=value;press($("#version"),version);
    $("#legend").innerHTML=labels.map((label,i)=>'<span class="'+
      (sizes[version][i]?'':'sealed')+'">'+label.split(" ")[0]+'</span>').join("");
    $("#ports").innerHTML=sizes[version].map((d,i)=>{
      const [id,name]=labels[i].split(" ");
      return '<div class="'+(d?'':'sealed')+'"><b>'+id+'</b>'+name+'<span>'+
        (d?'Ø '+d:'封闭')+'</span></div>';
    }).join("");
    repaint();
  }
  for(const b of $("#mode").children)b.onclick=()=>setMode(b.value);
  for(const b of $("#version").children)b.onclick=()=>setVersion(b.value);
  $("#envelopes").onchange=()=>mode==="closed"?setMode("open"):repaint();
  $("#reset").onclick=reset;
  $("#bottom").onclick=()=>{
    if(mode==="split")setMode("open");
    yaw=0;tilt=-Math.PI/2;zoom=1;repaint();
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
    if(points.size===1){yaw+=(e.clientX-x)*.009;tilt+=(e.clientY-y)*.009;repaint()}
  };
  canvas.onlostpointercapture=canvas.onpointercancel=canvas.onpointerup=e=>points.delete(e.pointerId);
  canvas.onkeydown=e=>{
    if(!["ArrowUp","ArrowDown","ArrowLeft","ArrowRight"].includes(e.key))return;
    e.preventDefault();
    yaw+=.12*((e.key==="ArrowRight")-(e.key==="ArrowLeft"));
    tilt+=.12*((e.key==="ArrowDown")-(e.key==="ArrowUp"));repaint();
  };
  reset();setVersion(version);resize();new ResizeObserver(resize).observe(canvas);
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


if __name__ == "__main__":
    sizes = json.loads((OUT/"checks.json").read_text(encoding="utf-8"))["diameters"]
    page = PAGE.replace("__MESHES__", json.dumps(assemble())).replace("__DIAMETERS__", json.dumps(sizes))
    (OUT/"viewer.html").write_text(page, encoding="utf-8")
