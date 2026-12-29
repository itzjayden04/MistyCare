// Live 3D Aisty (owner request 2026-12-30). A small ray-marched model drawn with
// plain WebGL: no library and no download. It mirrors the commands the robot
// received (face, light, head, arms, wheels), not a camera view of the robot.
(() => {
  const canvas = document.getElementById("aisty3d");
  if (!canvas) return;
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const target = { yaw: 0, pitch: 0, roll: 0, left: 90, right: 90, drive: 0, turn: 0, light: [0.1, 0.3, 1], light2: null, pattern: "SOLID", period: 2000, face: "NEUTRAL", talking: 0 };
  const now = { yaw: 0, pitch: 0, roll: 0, left: 90, right: 90, tread: [0, 0], spin: 0 };
  let orbit = 0.45, tilt = 0.12, dirty = true;

  window.Aisty3D = Object.freeze({
    set(state) {
      if (state.head) { target.yaw = state.head.yaw; target.pitch = state.head.pitch; target.roll = state.head.roll; }
      if (state.arms) { target.left = state.arms.left; target.right = state.arms.right; }
      if (state.light) {
        target.light = state.light.rgb.map((v) => v / 255);
        target.light2 = state.light.rgb2 ? state.light.rgb2.map((v) => v / 255) : null;
        target.pattern = state.light.pattern; target.period = state.light.period_ms || 2000;
      }
      if (state.expression) target.face = state.expression;
      target.drive = state.wheels ? state.wheels.linear : 0;
      target.turn = state.wheels ? state.wheels.angular : 0;
      dirty = true;
    },
    talk(seconds) { target.talking = performance.now() + seconds * 1000; dirty = true; },
  });

  // ---- Face: drawn on a small canvas and used as the screen texture ----
  const face = document.createElement("canvas"); face.width = 256; face.height = 160;
  const f = face.getContext("2d");
  const drawFace = (time) => {
    const mood = target.face, talking = performance.now() < target.talking;
    f.fillStyle = "#050a18"; f.fillRect(0, 0, 256, 160);
    f.fillStyle = f.strokeStyle = "#8fe3ff"; f.lineWidth = 9; f.lineCap = "round";
    const blink = !still && time % 4200 < 130, eye = (x, side) => {
      const y = 66;
      f.save(); f.translate(x, y);
      if (mood === "SLEEPY" || blink) { f.beginPath(); f.moveTo(-22, 6); f.quadraticCurveTo(0, 16, 22, 6); f.stroke(); }
      else if (mood === "LOVE") { f.fillStyle = "#ff7ea8"; f.beginPath(); f.moveTo(0, 26); f.bezierCurveTo(-42, -4, -20, -34, 0, -12); f.bezierCurveTo(20, -34, 42, -4, 0, 26); f.fill(); }
      else if (mood === "HAPPY") { f.beginPath(); f.moveTo(-22, 10); f.quadraticCurveTo(0, -28, 22, 10); f.stroke(); }
      else {
        const big = mood === "SURPRISED" || mood === "PANIC" ? 29 : 22;
        f.beginPath(); f.ellipse(0, 0, big * 0.82, big, 0, 0, 7); f.fill();
        f.fillStyle = "#050a18"; f.beginPath(); f.arc(mood === "CURIOUS" ? 5 : 0, mood === "CURIOUS" ? -6 : 0, mood === "PANIC" ? 6 : 10, 0, 7); f.fill();
        if (mood === "WORRIED" || mood === "SAD" || mood === "PANIC") { f.beginPath(); f.moveTo(-26, side * 9 - 34); f.lineTo(26, -side * 9 - 34); f.stroke(); }
      }
      f.restore();
    };
    eye(78, -1); eye(178, 1);
    f.beginPath();
    const open = talking ? 5 + 9 * Math.abs(Math.sin(time / 95)) : 0;
    if (open || mood === "SURPRISED" || mood === "PANIC") { f.ellipse(128, 126, 17, open || 13, 0, 0, 7); f.fill(); }
    else { const curve = { SAD: -14, WORRIED: -9, NEUTRAL: 5, SLEEPY: 3, CURIOUS: 6 }[mood] ?? 16; f.moveTo(104, 124); f.quadraticCurveTo(128, 124 + curve, 152, 124); f.lineWidth = 7; f.stroke(); }
  };

  const gl = canvas.getContext("webgl", { alpha: true, antialias: false, powerPreference: "low-power" });
  if (!gl) { // no 3D on this computer: show the face only
    const flat = canvas.getContext("2d");
    if (flat) setInterval(() => { if (!canvas.offsetParent) return; drawFace(performance.now()); canvas.width = 512; canvas.height = 320; flat.drawImage(face, 96, 60, 320, 200); }, 200);
    return;
  }

  const VERTEX = "attribute vec2 p; void main(){ gl_Position = vec4(p, 0., 1.); }";
  const FRAGMENT = `precision highp float;
    uniform vec2 size; uniform vec2 view; uniform vec3 head; uniform vec2 arms; uniform vec2 tread; uniform float spin; uniform vec3 light; uniform sampler2D screen;
    mat2 rot(float a){ float c=cos(a), s=sin(a); return mat2(c,-s,s,c); }
    float box(vec3 p, vec3 b, float r){ vec3 q=abs(p)-b+r; return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-r; }
    float cap(vec3 p, vec3 a, vec3 b, float r){ vec3 pa=p-a, ba=b-a; return length(pa-ba*clamp(dot(pa,ba)/dot(ba,ba),0.,1.))-r; }
    float cyl(vec3 p, float h, float r){ vec2 d=abs(vec2(length(p.yz),p.x))-vec2(r,h); return min(max(d.x,d.y),0.)+length(max(d,0.))-.015; }
    vec2 pick(vec2 a, vec2 b){ return a.x<b.x?a:b; }
    vec3 toHead(vec3 p){ p-=vec3(0.,1.06,0.); p.xz=rot(-head.x)*p.xz; p.yz=rot(head.y)*p.yz; p.xy=rot(head.z)*p.xy; return p; }
    float arm(vec3 p, float side, float a){ vec3 s=vec3(side*.40,.86,0.); vec3 e=s+vec3(side*.07,-sin(a),cos(a))*.40; return min(cap(p,s,e,.062), length(p-e)-.092); }
    // materials: 1 white shell, 2 dark, 3 head, 4 light, 5 tread
    vec2 map(vec3 p){
      p.xz=rot(spin)*p.xz;
      vec2 r=vec2(box(p-vec3(0.,.66,-.01),vec3(.33-.10*(p.y-.66),.31,.23),.17),1.);
      r=pick(r,vec2(box(p-vec3(0.,.29,0.),vec3(.26,.10,.24),.07),2.));
      vec3 q=p; q.x=abs(q.x);
      r=pick(r,vec2(box(q-vec3(.35,.19,0.),vec3(.085,.18,.42),.16),5.));
      r=pick(r,vec2(length((p-vec3(0.,.76,.215))*vec3(1.,1.,2.))-.062,4.));
      r=pick(r,vec2(cap(p,vec3(0.,.9,0.),vec3(0.,1.12,0.),.10),2.));
      r=pick(r,vec2(min(arm(p,1.,arms.x),arm(p,-1.,arms.y)),1.));
      vec3 h=toHead(p)-vec3(0.,.29,.02);
      r=pick(r,vec2(box(h,vec3(.45,.285,.25),.20),3.));
      h.x=abs(h.x);
      r=pick(r,vec2(cyl(h-vec3(.455,0.,-.02),.035,.115),2.));
      return r;
    }
    vec3 normal(vec3 p){ vec2 e=vec2(.0015,0.); return normalize(vec3(map(p+e.xyy).x-map(p-e.xyy).x,map(p+e.yxy).x-map(p-e.yxy).x,map(p+e.yyx).x-map(p-e.yyx).x)); }
    void main(){
      vec2 uv=(gl_FragCoord.xy*2.-size)/size.y;
      vec3 ro=vec3(0.,.86,5.1), rd=normalize(vec3(uv*.255,-1.));
      ro.y-=.86; ro.yz=rot(view.y)*ro.yz; rd.yz=rot(view.y)*rd.yz; ro.xz=rot(view.x)*ro.xz; rd.xz=rot(view.x)*rd.xz; ro.y+=.86;
      float t=3.6, mat=0.; vec3 p;
      for(int i=0;i<64;i++){ p=ro+rd*t; vec2 d=map(p); if(d.x<.002){ mat=d.y; break; } t+=d.x*.9; if(t>7.2) break; }
      vec4 col=vec4(0.);
      if(mat>0.){
        vec3 n=normal(p), l=normalize(ro+vec3(1.6,2.6,.5)); vec3 w=p; w.xz=rot(spin)*w.xz;
        vec3 base=vec3(.90,.93,.99); float shine=.35;
        if(mat==2.) base=vec3(.08,.12,.24);
        if(mat==5.){ float side=w.x>0.?tread.x:tread.y; float along=abs(w.y-.19)>.1?w.z:w.y; base=mix(vec3(.05,.07,.14),vec3(.17,.23,.40),step(.5,fract(along*9.+side))); shine=.1; }
        float diffuse=max(dot(n,l),0.), rim=pow(1.-max(dot(n,-rd),0.),3.);
        float ao=clamp(map(p+n*.12).x/.12,0.,1.);
        vec3 c=base*(.30+.72*diffuse)*(.5+.5*ao)+shine*pow(max(dot(reflect(rd,n),l),0.),28.)+rim*vec3(.12,.36,.72);
        if(mat==4.) c=light*1.25+.12;
        if(mat==3.){ vec3 h=toHead(w)-vec3(0.,.29,.02); vec2 s=h.xy/vec2(.60,.375)+.5; vec2 k=abs(h.xy)-vec2(.30,.187)+.07; float edge=length(max(k,0.))-.07;
          if(h.z>.12&&edge<0.) c=texture2D(screen,vec2(s.x,1.-s.y)).rgb*1.1+.05*pow(max(dot(reflect(rd,n),l),0.),12.); }
        c+=light*.10*max(0.,1.-length(w-vec3(0.,.76,.3))*2.2);
        col=vec4(c,1.);
      } else if(rd.y<0.){
        vec3 g=ro+rd*(-ro.y/rd.y); float r=length(g.xz);
        float shade=.62*smoothstep(.85,.2,r); float ring=.5*smoothstep(.03,0.,abs(r-.92));
        col=vec4(light*ring*.9+vec3(.2,.5,.9)*ring*.4,max(shade,ring));
        col.rgb*=1.;
      }
      gl_FragColor=vec4(col.rgb,col.a);
    }`;
  const compile = (type, source) => { const s = gl.createShader(type); gl.shaderSource(s, source); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.error("Aisty 3D:", gl.getShaderInfoLog(s)); return s; };
  const program = gl.createProgram();
  gl.attachShader(program, compile(gl.VERTEX_SHADER, VERTEX)); gl.attachShader(program, compile(gl.FRAGMENT_SHADER, FRAGMENT)); gl.linkProgram(program); gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.bindAttribLocation(program, 0, "p"); gl.vertexAttribPointer(gl.getAttribLocation(program, "p"), 2, gl.FLOAT, false, 0, 0);
  const u = {}; for (const name of ["size", "view", "head", "arms", "tread", "spin", "light", "screen"]) u[name] = gl.getUniformLocation(program, name);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);

  let drag = null;
  canvas.addEventListener("pointerdown", (e) => { drag = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener("pointermove", (e) => { if (!drag) return; orbit += (e.clientX - drag[0]) * 0.01; tilt = Math.max(-0.05, Math.min(0.7, tilt + (e.clientY - drag[1]) * 0.006)); drag = [e.clientX, e.clientY]; dirty = true; });
  for (const end of ["pointerup", "pointercancel"]) canvas.addEventListener(end, () => { drag = null; });

  const lightNow = (time) => {
    const a = target.light, b = target.light2;
    if (!b || target.pattern === "SOLID" || still) return a;
    const phase = (time % (target.period * 2)) / target.period, k = target.pattern === "BLINK" ? (phase < 1 ? 0 : 1) : (1 - Math.cos(phase * Math.PI)) / 2;
    return a.map((v, i) => v + (b[i] - v) * k);
  };

  const RAD = Math.PI / 180;
  let last = 0, scale = 1, slow = 0;
  const frame = (time) => {
    requestAnimationFrame(frame);
    if (document.hidden || !canvas.offsetParent || time - last < (still ? 400 : 32)) return;
    if (still && !dirty && performance.now() > target.talking) return;
    const step = Math.min(0.1, (time - last) / 1000), gap = time - last; last = time; dirty = false;
    // Weak graphics: draw fewer pixels instead of slowing the page down.
    slow = gap > 60 && gap < 500 ? slow + 1 : Math.max(0, slow - 1);
    if (slow > 12 && scale > 0.4) { scale *= 0.75; slow = 0; }
    const ease = still ? 1 : 1 - Math.exp(-step * 7);
    for (const k of ["yaw", "pitch", "roll", "left", "right"]) now[k] += (target[k] - now[k]) * ease;
    now.tread[0] += (target.drive + target.turn * 0.6) * step * 4; now.tread[1] += (target.drive - target.turn * 0.6) * step * 4;
    now.spin += (Math.max(-1, Math.min(1, target.turn)) * 0.5 - now.spin) * ease * 0.5;
    const ratio = Math.min(window.devicePixelRatio || 1, 1.5) * scale;
    const w = Math.max(2, Math.round(canvas.clientWidth * ratio)), h = Math.max(2, Math.round(canvas.clientHeight * ratio));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    gl.viewport(0, 0, w, h);
    drawFace(time);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, face);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    const breath = still ? 0 : Math.sin(time / 1300) * 1.2;
    gl.uniform2f(u.size, w, h); gl.uniform2f(u.view, still ? orbit : orbit + Math.sin(time / 5200) * 0.12, tilt);
    gl.uniform3f(u.head, now.yaw * RAD, (now.pitch + breath) * RAD, now.roll * RAD);
    gl.uniform2f(u.arms, now.left * RAD, now.right * RAD); gl.uniform2f(u.tread, now.tread[0], now.tread[1]); gl.uniform1f(u.spin, now.spin);
    gl.uniform3fv(u.light, lightNow(time)); gl.uniform1i(u.screen, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
  requestAnimationFrame(frame);
})();
