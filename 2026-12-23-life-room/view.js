// WebGL2 view of the posed mannequin: clay shading, one key light with a soft shadow, a floor. No library.
(function () {
  const VS = `#version 300 es
in vec3 p; in vec3 n; in vec3 r; uniform mat4 M, L; out vec3 P, N, R; out vec4 S; void main(){P=p;N=n;R=r;S=L*vec4(p,1.);gl_Position=M*vec4(p,1.);}`;
  const FS = `#version 300 es
precision highp float; precision highp sampler2DShadow; in vec3 P, N, R; in vec4 S; out vec4 o;
uniform vec3 light, eye, paper, skin, cloth, shade; uniform sampler2DShadow depth; uniform int mode; uniform float floorY; uniform vec3 foot; uniform float reach; uniform vec2 size;
float lit(vec3 n){ vec3 s=S.xyz/S.w*.5+.5; if(any(lessThan(s,vec3(0.)))||any(greaterThan(s,vec3(1.))))return 1.; float a=0.; float b=mode==1?.0006:.0022;
  for(int i=0;i<16;i++){ float t=float(i)*2.4, q=sqrt(float(i)+.5)/4.; a+=texture(depth,vec3(s.xy+vec2(cos(t),sin(t))*q*(mode==1?.0045:.0022),s.z-b)); } return a/16.; }
void main(){ vec3 n=normalize(N); float sh=lit(n);
  if(mode==1){ float d=length(P.xz-foot.xz)/reach; o=vec4(mix(paper, mix(shade,paper,.42), (1.-sh)*smoothstep(1.,.35,d)*smoothstep(0.,.07,min(gl_FragCoord.x/size.x,1.-gl_FragCoord.x/size.x))),1.); return; }
  vec3 v=normalize(eye-P); if(mode==0&&dot(n,v)<0.) n=normalize(n-1.02*dot(n,v)*v);
  if(mode==2){ vec3 k=mix(paper,shade,.34); o=vec4(mix(k,shade,.38)*.8+k*max(dot(n,light),0.)*sh*.75,1.); return; }
  // garment edges: signed distances in rest-pose space, softened over about a pixel
  vec3 c=skin; float ax=abs(R.x), y=R.y, w=max(fwidth(y)+fwidth(ax),.004);
  float sho=min(min(1.62-y,y+1.15),2.7-ax);
  float neckline=max(ax-(.95-.35*smoothstep(5.4,6.8,y)),(R.z>.1?6.05:6.2)-y);
  float ves=min(y-1.62,max(min(5.-y,1.5+(6.4-y)*.3-ax),min(min(7.-y,1.66-ax),neckline)));
  c=mix(c,mix(cloth,vec3(.88,.85,.80),.5),smoothstep(-w,w,ves)); c=mix(c,cloth,smoothstep(-w,w,sho));
  float d=max(dot(n,light),0.)*sh, sky=.5+.5*n.y, rim=pow(1.-max(dot(n,v),0.),3.);
  float bounce=max(dot(n,normalize(vec3(-light.x,-.35,-light.z))),0.);
  vec3 a=mix(shade,c,.30)*(.42+.30*sky)+shade*bounce*.13; vec3 h=normalize(light+v);
  vec3 col=mix(a,c,.0)+c*d*.92*vec3(1.05,1.,.94)+vec3(.10)*pow(max(dot(n,h),0.),28.)*sh; col=mix(col,shade,rim*.16);
  o=vec4(pow(col,vec3(.94)),1.); }`;
  // rest position with heights set to one build's hips and neck, so the same garment lines fit every build
  const rest = f => { const T = Fig.tall(f), r = Float32Array.from(f.v); for (let i = 1; i < r.length; i += 3) r[i] = T(r[i]); return r; };
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
  function make(canvas, f) {
    const g = canvas.getContext("webgl2", { antialias: true, preserveDrawingBuffer: true, alpha: false }); if (!g) return null;
    const sh = (t, s) => { const x = g.createShader(t); g.shaderSource(x, s); g.compileShader(x); if (!g.getShaderParameter(x, g.COMPILE_STATUS)) throw Error(g.getShaderInfoLog(x)); return x; };
    const pr = g.createProgram(); g.attachShader(pr, sh(g.VERTEX_SHADER, VS)); g.attachShader(pr, sh(g.FRAGMENT_SHADER, FS)); ["p", "n", "r"].forEach((a, i) => g.bindAttribLocation(pr, i, a)); g.linkProgram(pr); g.useProgram(pr);
    const u = n => g.getUniformLocation(pr, n), buf = [0, 1, 2, 3, 4].map(() => g.createBuffer()), va = g.createVertexArray(), fl = g.createVertexArray();
    g.bindVertexArray(va);
    [0, 1, 2].forEach(i => { g.bindBuffer(g.ARRAY_BUFFER, buf[i]); if (i === 2) g.bufferData(g.ARRAY_BUFFER, rest(f), g.STATIC_DRAW); g.enableVertexAttribArray(i); g.vertexAttribPointer(i, 3, g.FLOAT, false, 0, 0); });
    g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, buf[3]); g.bufferData(g.ELEMENT_ARRAY_BUFFER, f.tri, g.STATIC_DRAW);
    g.bindVertexArray(fl); g.bindBuffer(g.ARRAY_BUFFER, buf[4]); g.enableVertexAttribArray(0); g.vertexAttribPointer(0, 3, g.FLOAT, false, 0, 0); g.disableVertexAttribArray(1); g.vertexAttrib3f(1, 0, 1, 0);
    const N = 2048, tx = g.createTexture(), fb = g.createFramebuffer(); g.bindTexture(g.TEXTURE_2D, tx); g.texImage2D(g.TEXTURE_2D, 0, g.DEPTH_COMPONENT24, N, N, 0, g.DEPTH_COMPONENT, g.UNSIGNED_INT, null);
    for (const [k, v] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE], [g.TEXTURE_COMPARE_MODE, g.COMPARE_REF_TO_TEXTURE], [g.TEXTURE_COMPARE_FUNC, g.LEQUAL]]) g.texParameteri(g.TEXTURE_2D, k, v);
    g.bindFramebuffer(g.FRAMEBUFFER, fb); g.framebufferTexture2D(g.FRAMEBUFFER, g.DEPTH_ATTACHMENT, g.TEXTURE_2D, tx, 0); g.drawBuffers([g.NONE]); g.readBuffer(g.NONE);
    // a second program that only writes depth, so the shadow pass never reads its own texture
    const dp = g.createProgram(); g.attachShader(dp, sh(g.VERTEX_SHADER, "#version 300 es\nin vec3 p; uniform mat4 M; void main(){gl_Position=M*vec4(p,1.);}")); g.attachShader(dp, sh(g.FRAGMENT_SHADER, "#version 300 es\nprecision lowp float; void main(){}")); g.bindAttribLocation(dp, 0, "p"); g.linkProgram(dp);
    const dM = g.getUniformLocation(dp, "M");
    // the stool: a plain block, drawn in both passes
    const bx = g.createVertexArray(), bb = g.createBuffer(); g.bindVertexArray(bx); g.bindBuffer(g.ARRAY_BUFFER, bb); for (const i of [0, 1]) { g.enableVertexAttribArray(i); g.vertexAttribPointer(i, 3, g.FLOAT, false, 24, i * 12); } let last = null;
    const block = t => { if (last === t) return; last = t; const c = Math.cos(t.a), s = Math.sin(t.a), o = [], P = (i, j, k) => { const x = i * t.d, z = j * t.w; return [t.x + x * c + z * s, k ? t.top : t.bottom, t.z - x * s + z * c]; }, face = (n, ...q) => { const m = [n[0] * c + n[2] * s, n[1], -n[0] * s + n[2] * c]; for (const i of [0, 1, 2, 0, 2, 3]) o.push(...q[i], ...m); };
      face([0, 1, 0], P(-1, -1, 1), P(-1, 1, 1), P(1, 1, 1), P(1, -1, 1)); face([1, 0, 0], P(1, -1, 0), P(1, -1, 1), P(1, 1, 1), P(1, 1, 0)); face([-1, 0, 0], P(-1, -1, 0), P(-1, 1, 0), P(-1, 1, 1), P(-1, -1, 1)); face([0, 0, 1], P(-1, 1, 0), P(1, 1, 0), P(1, 1, 1), P(-1, 1, 1)); face([0, 0, -1], P(-1, -1, 0), P(-1, -1, 1), P(1, -1, 1), P(1, -1, 0)); g.bindBuffer(g.ARRAY_BUFFER, bb); g.bufferData(g.ARRAY_BUFFER, new Float32Array(o), g.DYNAMIC_DRAW); };
    let box = null, count = f.tri.length;
    function pose(v) {
      const n = Fig.normals(f, v); g.bindBuffer(g.ARRAY_BUFFER, buf[0]); g.bufferData(g.ARRAY_BUFFER, v, g.DYNAMIC_DRAW); g.bindBuffer(g.ARRAY_BUFFER, buf[1]); g.bufferData(g.ARRAY_BUFFER, n, g.DYNAMIC_DRAW);
      const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (let i = 0; i < v.length; i++) { const k = i % 3; if (v[i] < lo[k]) lo[k] = v[i]; if (v[i] > hi[k]) hi[k] = v[i]; } box = { lo, hi };
      return box;
    }
    // cam from Fig.camera; opt: colours, light turn, floor height (null = no floor)
    function draw(cam, opt) {
      const W = canvas.width, H = canvas.height, c = box.lo.map((x, i) => (x + box.hi[i]) / 2), rad = Math.hypot(...box.lo.map((x, i) => box.hi[i] - x)) / 2 + .5;
      const lt = (opt.light ?? .9), up = opt.up ?? .7, l = [Math.sin(lt) * Math.cos(up), Math.sin(up), Math.cos(lt) * Math.cos(up)];
      // orthographic light matrix
      const F = l.map(x => -x), R0 = [F[2], 0, -F[0]], rl = Math.hypot(...R0), R = R0.map(x => x / rl), U = [R[1]*F[2]-R[2]*F[1], R[2]*F[0]-R[0]*F[2], R[0]*F[1]-R[1]*F[0]].map(x => -x), dt = (a, b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
      const s = 1 / rad, L = new Float32Array([R[0]*s, U[0]*s, F[0]*s/2, 0, R[1]*s, U[1]*s, F[1]*s/2, 0, R[2]*s, U[2]*s, F[2]*s/2, 0, -dt(R, c)*s, -dt(U, c)*s, -dt(F, c)*s/2, 1]);
      g.enable(g.DEPTH_TEST); g.useProgram(dp); g.bindFramebuffer(g.FRAMEBUFFER, fb); g.viewport(0, 0, N, N); g.clear(g.DEPTH_BUFFER_BIT); g.uniformMatrix4fv(dM, false, L); g.bindVertexArray(va); g.enable(g.POLYGON_OFFSET_FILL); g.polygonOffset(2, 4); g.drawElements(g.TRIANGLES, count, g.UNSIGNED_SHORT, 0); if (opt.stool) { block(opt.stool); g.bindVertexArray(bx); g.drawArrays(g.TRIANGLES, 0, 30); } g.disable(g.POLYGON_OFFSET_FILL);
      g.bindFramebuffer(g.FRAMEBUFFER, null); g.viewport(0, 0, W, H); const col = opt.colors, pa = hex(col.paper); g.clearColor(...pa, 1); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT); g.useProgram(pr);
      g.uniformMatrix4fv(u("M"), false, cam.matrix(W / H, 1, 400)); g.uniformMatrix4fv(u("L"), false, L); g.uniform3fv(u("light"), l); g.uniform3fv(u("eye"), cam.eye);
      for (const k of ["paper", "skin", "cloth", "shade"]) g.uniform3fv(u(k), hex(col[k]));
      g.uniform2f(u("size"), W, H); g.uniform1i(u("mode"), 0); g.bindVertexArray(va); g.drawElements(g.TRIANGLES, count, g.UNSIGNED_SHORT, 0);
      if (opt.stool) { g.uniform1i(u("mode"), 2); g.bindVertexArray(bx); g.drawArrays(g.TRIANGLES, 0, 30); }
      if (opt.floor != null) { const y = opt.floor, a = rad * 6; g.bindBuffer(g.ARRAY_BUFFER, buf[4]); g.bufferData(g.ARRAY_BUFFER, new Float32Array([c[0]-a, y, c[2]-a, c[0]-a, y, c[2]+a, c[0]+a, y, c[2]-a, c[0]+a, y, c[2]+a]), g.DYNAMIC_DRAW); g.bindVertexArray(fl); g.uniform1i(u("mode"), 1); g.uniform3f(u("foot"), c[0], y, c[2]); g.uniform1f(u("reach"), rad * 2.6); g.drawArrays(g.TRIANGLE_STRIP, 0, 4); }
    }
    return { pose, draw, canvas };
  }
  self.View = { make };
})();
