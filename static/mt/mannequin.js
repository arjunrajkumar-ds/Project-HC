/* MTMannequin — a procedural three.js fighter that performs combos.
 *   const m = MTMannequin.create({style, colors, view, interactive, trails, floor})
 *   m.mount(hostEl)                    moves the one canvas into a host (each concept keeps a single WebGL context)
 *   m.play(codes, timingMs, {loop, speed, rest, onStrike(i, code), onCycle})   timing = impact-to-impact gaps
 *   m.idle() · m.setSpeed(x) · m.setView(azDeg, elDeg) · m.restyle({...})
 * Poses are written as bone DIRECTIONS in the fighter's frame (+z toward the opponent, +x = fighter's left, +y up).
 * Orthodox: left = lead. A strike is guard → key pose → guard, added on top of the guard, so overlapping strikes blend.
 * Styles: 'solid' (lit, shaded) · 'toon' (flat bands + ink outline) · 'outline' (paper fill + ink line) · 'holo' (dark + rim glow).
 */
(function(){
  const T = window.THREE;
  const V = (x, y, z) => new T.Vector3(x, y, z).normalize();
  const DOWN = new T.Vector3(0, -1, 0);

  // ── poses ──────────────────────────────────────────────────────────────────
  // scalar keys: crouch (m), pelvisYaw, chestYaw (relative), chestPitch (+ = lean forward), chestRoll (+ = lean to fighter's right), headPitch, lFootYaw, rFootYaw
  // direction keys: lUp lFore rUp rFore lThigh lShin rThigh rShin (in the root frame)
  const GUARD = {
    crouch: .05, pelvisYaw: -.55, chestYaw: -.1, chestPitch: .1, chestRoll: 0, headPitch: .15, lFootYaw: -.35, rFootYaw: -.9,
    lUp: V(.02, -.72, .62), lFore: V(-.34, .86, .32), rUp: V(-.06, -.8, .52), rFore: V(.34, .88, .2),
    lThigh: V(.08, -.9, .44), lShin: V(.02, -1, .02), rThigh: V(-.12, -.9, -.42), rShin: V(-.02, -1, .16)
  };
  const P = {
    '1':  {chestYaw: -.3, chestPitch: .16, lUp: V(-.12, .04, 1), lFore: V(-.12, .06, 1), crouch: .06, headPitch: .22},
    '2':  {pelvisYaw: -.05, chestYaw: .45, chestPitch: .2, rUp: V(.16, .06, 1), rFore: V(.16, .07, 1), rShin: V(-.05, -.97, .25), rFootYaw: -.35, lFore: V(-.4, .84, .3)},
    '3':  {pelvisYaw: -.1, chestYaw: .55, chestPitch: .12, lUp: V(.78, .02, .6), lFore: V(-.86, .05, .5), lFootYaw: .35, crouch: .07},
    '4':  {pelvisYaw: -.75, chestYaw: -.6, chestPitch: .12, rUp: V(-.8, .02, .58), rFore: V(.86, .05, .5), rFootYaw: -.2, crouch: .07},
    '5':  {chestYaw: .25, chestPitch: -.08, crouch: .1, lUp: V(.12, -.5, .86), lFore: V(-.1, .97, .2)},
    '6':  {pelvisYaw: -.1, chestYaw: .3, chestPitch: -.08, crouch: .1, rUp: V(-.1, -.48, .88), rFore: V(.1, .97, .2), rFootYaw: -.35},
    'RK': {pelvisYaw: 1.15, chestYaw: .25, chestPitch: -.35, chestRoll: -.3, crouch: -.02, lFootYaw: 1.4,
           rThigh: V(.28, .32, 1), rShin: V(.34, .36, 1), lThigh: V(0, -1, .03), lShin: V(0, -1, 0),
           rUp: V(-.35, -.9, -.4), rFore: V(-.15, -.95, -.35), lUp: V(.2, -.25, .95), lFore: V(-.2, .7, .7)},
    'LK': {pelvisYaw: -1.65, chestYaw: -.2, chestPitch: -.35, chestRoll: .3, crouch: -.02, rFootYaw: -2.1,
           lThigh: V(-.28, .32, 1), lShin: V(-.34, .36, 1), rThigh: V(0, -1, -.03), rShin: V(0, -1, 0),
           lUp: V(.35, -.9, -.4), lFore: V(.15, -.95, -.35), rUp: V(-.2, -.25, .95), rFore: V(.2, .7, .7)},
    'RLK':{pelvisYaw: .9, chestYaw: .2, chestPitch: -.12, chestRoll: -.12, crouch: .06, lFootYaw: 1.1,
           rThigh: V(.22, -.32, 1), rShin: V(.34, -.62, .82), lThigh: V(0, -.98, .1), lShin: V(0, -1, -.04),
           rUp: V(-.3, -.9, -.3), rFore: V(-.1, -.95, -.3)},
    'LLK':{pelvisYaw: -1.4, chestYaw: -.15, chestPitch: -.12, chestRoll: .12, crouch: .06, rFootYaw: -1.9,
           lThigh: V(-.22, -.32, 1), lShin: V(-.34, -.62, .82), rThigh: V(0, -.98, -.06), rShin: V(0, -1, .04),
           lUp: V(.3, -.9, -.3), lFore: V(.1, -.95, -.3)},
    'LT': {pelvisYaw: -.75, chestPitch: -.32, crouch: .02, lThigh: V(-.02, .22, 1), lShin: V(-.02, .14, 1), lFoot: 'up', rThigh: V(-.05, -1, -.12), rShin: V(0, -1, .05)},
    'RT': {pelvisYaw: .1, chestYaw: .1, chestPitch: -.32, crouch: .02, rThigh: V(.04, .22, 1), rShin: V(.04, .14, 1), rFoot: 'up', lThigh: V(.04, -1, .06), lShin: V(0, -1, -.04), lFootYaw: .2},
    'RKN':{pelvisYaw: .35, chestYaw: .05, chestPitch: -.28, crouch: -.04, rThigh: V(.05, .45, 1), rShin: V(.02, -.9, .42), rFoot: 'point', lThigh: V(.02, -1, .04), lShin: V(0, -1, 0), lFootYaw: .5,
           lUp: V(-.05, .08, 1), lFore: V(-.4, .05, .92), rUp: V(.08, .08, 1), rFore: V(.4, .05, .92)},
    'LKN':{pelvisYaw: -.9, chestPitch: -.28, crouch: -.04, lThigh: V(-.05, .45, 1), lShin: V(-.02, -.9, .42), lFoot: 'point', rThigh: V(-.02, -1, -.04), rShin: V(0, -1, 0),
           lUp: V(-.05, .08, 1), lFore: V(-.4, .05, .92), rUp: V(.08, .08, 1), rFore: V(.4, .05, .92)},
    'RE': {pelvisYaw: -.05, chestYaw: .55, chestPitch: .2, rUp: V(.1, .3, 1), rFore: V(.95, .2, -.25), rFootYaw: -.35, crouch: .07},
    'LE': {pelvisYaw: -.15, chestYaw: .55, chestPitch: .18, lUp: V(-.1, .3, 1), lFore: V(-.95, .2, -.25), lFootYaw: .3, crouch: .07},
    'CHK':{pelvisYaw: -.6, chestPitch: .06, crouch: .02, lThigh: V(.42, .3, .86), lShin: V(.1, -1, .12), lFoot: 'flex', rThigh: V(-.04, -1, -.06), rShin: V(0, -1, .03),
           lUp: V(.1, -.55, .82), lFore: V(-.2, .95, .2)},
    'SLP':{chestRoll: .42, chestPitch: .3, chestYaw: -.05, crouch: .14, headPitch: .3, lThigh: V(.1, -.8, .58), lShin: V(.02, -1, -.1), rThigh: V(-.16, -.86, -.5)}
  };
  const SCALARS = ['crouch', 'pelvisYaw', 'chestYaw', 'chestPitch', 'chestRoll', 'headPitch', 'lFootYaw', 'rFootYaw'];
  const DIRS = ['lUp', 'lFore', 'rUp', 'rFore', 'lThigh', 'lShin', 'rThigh', 'rShin'];
  // which segments light up while a strike is out
  const LIMB = code => {
    const s = MT.STRIKES[code], L = s.side === 'lead' ? 'l' : 'r';
    if(s.limb === 'hand') return [L + 'Up', L + 'Fore', L + 'Glove'];
    if(s.limb === 'elbow') return [L + 'Up', L + 'Fore'];
    if(s.limb === 'leg' || s.limb === 'knee') return [L + 'Thigh', L + 'Shin', L + 'Foot'];
    if(code === 'CHK') return ['lThigh', 'lShin', 'lFoot'];
    return ['head'];
  };

  const ease = {out: k => 1 - Math.pow(1 - k, 3), inout: k => k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2};

  // ── build ────────────────────────────────────────────────────────────────
  const STYLE_DEFAULTS = {
    solid:   {bg: null, body: '#30333c', skin: '#3a3e48', glove: '#c8282e', gloveR: '#c8282e', shorts: '#1d4fd8', flash: '#ffd166', outline: null, light: 'stage'},
    toon:    {bg: null, body: '#141414', skin: '#141414', glove: '#ff3d9a', gloveR: '#ff3d9a', shorts: '#ffe600', flash: '#ff3d9a', outline: '#111', outlineW: .014, light: 'flat'},
    outline: {bg: null, body: '#efe9dc', skin: '#efe9dc', glove: '#efe9dc', gloveR: '#efe9dc', shorts: '#efe9dc', flash: '#c4361c', outline: '#1d1b18', outlineW: .012, light: 'none'},
    holo:    {bg: null, body: '#1b2028', skin: '#222833', glove: '#2b3340', gloveR: '#2b3340', shorts: '#2b3340', flash: '#c6ff3d', outline: null, light: 'rim', rim: '#c6ff3d'}
  };

  function create(opt){
    opt = opt || {};
    const style = opt.style || 'solid', C = Object.assign({}, STYLE_DEFAULTS[style], opt.colors || {});
    const wrap = document.createElement('div'); wrap.className = 'mq';
    wrap.style.cssText = 'position:absolute;inset:0;touch-action:none;';
    const renderer = new T.WebGLRenderer({antialias: true, alpha: true, preserveDrawingBuffer: !!opt.preserve});
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.outputEncoding = T.sRGBEncoding;
    if(C.light === 'stage') { renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFSoftShadowMap; }
    renderer.domElement.style.cssText = 'display:block;width:100%;height:100%;';
    wrap.appendChild(renderer.domElement);
    const scene = new T.Scene(), cam = new T.PerspectiveCamera(28, 1, .1, 50);

    // lights
    if(C.light === 'stage'){
      scene.add(new T.HemisphereLight('#9aa4c0', '#101014', .55));
      const key = new T.SpotLight('#fff4e0', 2.2, 12, .55, .5, 1); key.position.set(.6, 5.5, 2.2); key.target.position.set(0, .9, 0);
      key.castShadow = true; key.shadow.mapSize.set(1024, 1024); key.shadow.bias = -.0004; scene.add(key, key.target);
      const red = new T.DirectionalLight(C.rimA || '#ff2a3a', 1.1); red.position.set(-3, 1.6, -1.5); scene.add(red);
      const blue = new T.DirectionalLight(C.rimB || '#2f6bff', 1.1); blue.position.set(3, 1.4, -1.8); scene.add(blue);
    } else if(C.light === 'flat'){
      scene.add(new T.AmbientLight('#fff', .55)); const d = new T.DirectionalLight('#fff', .8); d.position.set(2, 3, 3); scene.add(d);
    } else if(C.light === 'rim'){
      scene.add(new T.AmbientLight('#8fa0b8', .35)); const k = new T.DirectionalLight('#dfe6f2', .7); k.position.set(2, 4, 3); scene.add(k);
      const r1 = new T.DirectionalLight(C.rim, 1.4); r1.position.set(-2.5, 1.5, -2.5); scene.add(r1);
      const r2 = new T.DirectionalLight(C.rim, .9); r2.position.set(2.5, 2, -2); scene.add(r2);
    }

    const mats = {}; let gradientMap = null;
    if(style === 'toon'){ const d = new Uint8Array([90, 90, 90, 255, 190, 190, 190, 255, 255, 255, 255, 255]); gradientMap = new T.DataTexture(d, 3, 1, T.RGBAFormat); gradientMap.needsUpdate = true; gradientMap.minFilter = gradientMap.magFilter = T.NearestFilter; }
    const mat = (hex) => {
      if(style === 'outline') return new T.MeshBasicMaterial({color: hex});
      if(style === 'toon') return new T.MeshToonMaterial({color: hex, gradientMap});
      return new T.MeshStandardMaterial({color: hex, roughness: style === 'holo' ? .35 : .58, metalness: style === 'holo' ? .25 : .05, emissive: '#000'});
    };
    const outlineMat = C.outline ? new T.MeshBasicMaterial({color: C.outline, side: T.BackSide}) : null;

    const parts = {}; // name → {group, meshes:[mesh], base:color}
    function capsule(name, r, seg, color, parent){   // seg = joint-to-joint length; caps overlap the joints
      const g = new T.Group(); parent.add(g); const len = Math.max(.02, seg - r * 1.1);
      const m = mat(color), mesh = new T.Mesh(new T.CapsuleGeometry(r, len, 6, 14), m); mesh.position.y = -seg / 2;
      mesh.castShadow = true; g.add(mesh);
      if(outlineMat){ const o = new T.Mesh(mesh.geometry, outlineMat); const w = C.outlineW; o.scale.set((r + w) / r, (len / 2 + r + w) / (len / 2 + r), (r + w) / r); mesh.add(o); }
      parts[name] = {group: g, mesh, mat: m, base: new T.Color(color)};
      return g;
    }
    function ball(name, r, color, parent, pos, scale){
      const m = mat(color), mesh = new T.Mesh(new T.SphereGeometry(r, 20, 14), m); mesh.position.copy(pos); if(scale) mesh.scale.copy(scale); mesh.castShadow = true; parent.add(mesh);
      if(outlineMat){ const o = new T.Mesh(mesh.geometry, outlineMat); o.scale.setScalar((r + C.outlineW) / r); mesh.add(o); }
      parts[name] = {group: mesh, mesh, mat: m, base: new T.Color(color)}; return mesh;
    }

    const root = new T.Group(); scene.add(root);
    const pelvis = new T.Group(); pelvis.position.y = .98; root.add(pelvis);
    // shorts block + torso
    const hipMesh = new T.Mesh(new T.CapsuleGeometry(.13, .14, 6, 14), mat(C.shorts)); hipMesh.rotation.z = Math.PI / 2; hipMesh.scale.set(1, 1, .9); hipMesh.castShadow = true; pelvis.add(hipMesh);
    if(outlineMat){ const o = new T.Mesh(hipMesh.geometry, outlineMat); o.scale.setScalar(1.08); hipMesh.add(o); }
    parts.hips = {group: hipMesh, mesh: hipMesh, mat: hipMesh.material, base: new T.Color(C.shorts)};
    const chest = new T.Group(); chest.position.y = .08; pelvis.add(chest); chest.rotation.order = 'YXZ';
    const torso = new T.Mesh(new T.CapsuleGeometry(.15, .3, 6, 16), mat(C.body)); torso.position.y = .24; torso.scale.set(1.18, 1, .78); torso.castShadow = true; chest.add(torso);
    if(outlineMat){ const o = new T.Mesh(torso.geometry, outlineMat); o.scale.set(1.06, 1.04, 1.08); torso.add(o); }
    parts.torso = {group: torso, mesh: torso, mat: torso.material, base: new T.Color(C.body)};
    const neck = new T.Group(); neck.position.y = .5; chest.add(neck);
    ball('head', .105, C.skin, neck, new T.Vector3(0, .1, .01), new T.Vector3(.92, 1.08, 1));
    const shoulderY = .4, shoulderX = .2;
    const lSh = new T.Group(); lSh.position.set(shoulderX, shoulderY, 0); chest.add(lSh);
    const rSh = new T.Group(); rSh.position.set(-shoulderX, shoulderY, 0); chest.add(rSh);
    const lUp = capsule('lUp', .05, .29, C.skin, lSh), rUp = capsule('rUp', .05, .29, C.skin, rSh);
    const lEl = new T.Group(); lEl.position.y = -.29; lUp.add(lEl); const rEl = new T.Group(); rEl.position.y = -.29; rUp.add(rEl);
    const lFore = capsule('lFore', .043, .26, C.skin, lEl), rFore = capsule('rFore', .043, .26, C.skin, rEl);
    ball('lGlove', .072, C.glove, lFore, new T.Vector3(0, -.3, 0), new T.Vector3(1, 1.15, 1.05));
    ball('rGlove', .072, C.gloveR, rFore, new T.Vector3(0, -.3, 0), new T.Vector3(1, 1.15, 1.05));
    const lHip = new T.Group(); lHip.position.set(.095, -.04, 0); pelvis.add(lHip);
    const rHip = new T.Group(); rHip.position.set(-.095, -.04, 0); pelvis.add(rHip);
    const lThigh = capsule('lThigh', .072, .44, C.skin, lHip), rThigh = capsule('rThigh', .072, .44, C.skin, rHip);
    const lKn = new T.Group(); lKn.position.y = -.44; lThigh.add(lKn); const rKn = new T.Group(); rKn.position.y = -.44; rThigh.add(rKn);
    const lShin = capsule('lShin', .055, .44, C.skin, lKn), rShin = capsule('rShin', .055, .44, C.skin, rKn);
    const footGeo = new T.BoxGeometry(.085, .055, .2);
    function foot(name, parent){
      const g = new T.Group(); g.position.y = -.46; parent.add(g);
      const m = mat(C.skin), mesh = new T.Mesh(footGeo, m); mesh.position.set(0, -.02, .06); mesh.castShadow = true; g.add(mesh);
      if(outlineMat){ const o = new T.Mesh(footGeo, outlineMat); o.scale.set(1.3, 1.45, 1.12); mesh.add(o); }
      parts[name] = {group: g, mesh, mat: m, base: new T.Color(C.skin)}; return g;
    }
    const lFoot = foot('lFoot', lShin), rFoot = foot('rFoot', rShin);

    // floor
    let floor = null;
    if(opt.floor !== false){
      const cv = document.createElement('canvas'); cv.width = cv.height = 128; const g = cv.getContext('2d');
      const grd = g.createRadialGradient(64, 64, 4, 64, 64, 64); grd.addColorStop(0, C.shadow || 'rgba(0,0,0,.55)'); grd.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = grd; g.fillRect(0, 0, 128, 128);
      floor = new T.Mesh(new T.PlaneGeometry(1.6, 1.6), new T.MeshBasicMaterial({map: new T.CanvasTexture(cv), transparent: true, depthWrite: false}));
      floor.rotation.x = -Math.PI / 2; floor.position.y = .002; scene.add(floor);
      if(C.light === 'stage'){ const sh = new T.Mesh(new T.PlaneGeometry(6, 6), new T.ShadowMaterial({opacity: .45})); sh.rotation.x = -Math.PI / 2; sh.receiveShadow = true; scene.add(sh); }
    }

    // trails (glove / foot tips)
    const TRAIL_N = 26, trails = {};
    if(opt.trails){
      ['lGlove', 'rGlove', 'lFoot', 'rFoot'].forEach(k => {
        const geo = new T.BufferGeometry(), pos = new Float32Array(TRAIL_N * 3), col = new Float32Array(TRAIL_N * 3);
        geo.setAttribute('position', new T.BufferAttribute(pos, 3)); geo.setAttribute('color', new T.BufferAttribute(col, 3));
        const line = new T.Line(geo, new T.LineBasicMaterial({vertexColors: true, transparent: true, opacity: .95})); line.frustumCulled = false; scene.add(line);
        trails[k] = {geo, pos, col, pts: [], on: 0};
      });
    }

    // ── pose application ───────────────────────────────────────────────────
    const tmpQ = new T.Quaternion(), worldQ = new T.Quaternion(), inv = new T.Quaternion(), tmpV = new T.Vector3(), up = new T.Vector3(0, 1, 0);
    function setBone(group, dir, parentWorld){
      worldQ.setFromUnitVectors(DOWN, dir);
      inv.copy(parentWorld).invert(); group.quaternion.copy(inv.multiply(worldQ));
    }
    const pw = new T.Quaternion();
    function apply(p){
      pelvis.rotation.set(0, p.pelvisYaw, 0);
      chest.rotation.set(p.chestPitch, p.chestYaw, -p.chestRoll);
      neck.rotation.set(-p.chestPitch * .6 + p.headPitch * .5, -p.chestYaw * .45, p.chestRoll * .5);
      root.updateMatrixWorld(true);
      // arms: parents are the shoulders (chest frame) then the upper arm
      chest.getWorldQuaternion(pw); setBone(lUp, p.lUp, pw); setBone(rUp, p.rUp, pw);
      lUp.updateMatrixWorld(true); rUp.updateMatrixWorld(true);
      lUp.getWorldQuaternion(pw); setBone(lFore, p.lFore, pw);
      rUp.getWorldQuaternion(pw); setBone(rFore, p.rFore, pw);
      pelvis.getWorldQuaternion(pw); setBone(lThigh, p.lThigh, pw); setBone(rThigh, p.rThigh, pw);
      lThigh.updateMatrixWorld(true); rThigh.updateMatrixWorld(true);
      lThigh.getWorldQuaternion(pw); setBone(lShin, p.lShin, pw);
      rThigh.getWorldQuaternion(pw); setBone(rShin, p.rShin, pw);
      root.updateMatrixWorld(true);
      footPose(lFoot, lShin, p.lFoot, p.lFootYaw, p.lShin); footPose(rFoot, rShin, p.rFoot, p.rFootYaw, p.rShin);
      // grounding: lowest foot sits on the floor
      root.position.y = 0; root.updateMatrixWorld(true);
      let minY = Infinity; [lFoot, rFoot].forEach(f => { f.getWorldPosition(tmpV); minY = Math.min(minY, tmpV.y - .05); });
      root.position.y = -minY + Math.max(0, p.bounce || 0); root.updateMatrixWorld(true);
      if(floor){ pelvis.getWorldPosition(tmpV); floor.position.x = tmpV.x * .6; floor.position.z = tmpV.z * .6; }
    }
    const fq = new T.Quaternion(), e = new T.Euler();
    function footPose(f, shin, mode, yaw, shinDir){
      shin.getWorldQuaternion(pw);
      if(mode && mode.w > .5){ // pointed / up / flex: follow the shin, rotated
        const pitch = mode.k === 'up' ? -1.55 : mode.k === 'point' ? .9 : -.5;
        fq.setFromUnitVectors(DOWN, shinDir); e.set(pitch, 0, 0); tmpQ.setFromEuler(e); fq.multiply(tmpQ);
      } else { e.set(0, yaw, 0); fq.setFromEuler(e); }
      inv.copy(pw).invert(); f.quaternion.copy(inv.multiply(fq));
    }

    // blended pose = guard + Σ w·(strike − guard)
    const out = {};
    function blend(active, t){
      SCALARS.forEach(k => out[k] = GUARD[k]); DIRS.forEach(k => (out[k] = out[k] || new T.Vector3()).copy(GUARD[k]));
      out.lFoot = null; out.rFoot = null; let bounce = 0;
      active.forEach(a => {
        const p = P[a.code]; if(!a.w) return;
        SCALARS.forEach(k => { if(p[k] != null) out[k] += (p[k] - GUARD[k]) * a.w; });
        DIRS.forEach(k => { if(p[k]) out[k].addScaledVector(tmpV.copy(p[k]).sub(GUARD[k]), a.w); });
        ['lFoot', 'rFoot'].forEach(k => { if(p[k] && (!out[k] || out[k].w < a.w)) out[k] = {k: p[k], w: a.w}; });
      });
      DIRS.forEach(k => out[k].normalize());
      // Muay Thai rhythm bounce when nothing is out
      const busy = active.reduce((m, a) => Math.max(m, a.w), 0);
      bounce = Math.sin(t * 4.4) * .018 * (1 - busy);
      out.bounce = bounce; out.chestYaw += Math.sin(t * 2.2) * .04 * (1 - busy);
      out.lThigh.y -= bounce * .4; out.lThigh.normalize();
      return out;
    }

    // ── timeline ───────────────────────────────────────────────────────────
    let seq = null, clock = 0, speed = 1, cycleT = 0, fired = -1;
    const S = () => window.MT.STRIKES;
    function build(codes, timing, o){
      let impact = 0; const items = codes.map((c, i) => {
        const d = S()[c].dur; impact += i ? (timing && timing[i] != null ? timing[i] : 300) : d[0] + 260;
        return {code: c, start: impact - d[0], impact, hold: impact + d[1], end: impact + d[1] + d[2]};
      });
      const end = items.length ? items[items.length - 1].end : 0;
      return {items, len: end + (o.rest == null ? 1100 : o.rest), o};
    }
    function weights(ms){
      return seq ? seq.items.map(it => {
        let w = 0;
        if(ms >= it.start && ms < it.impact) w = ease.out((ms - it.start) / (it.impact - it.start));
        else if(ms >= it.impact && ms < it.hold) w = 1;
        else if(ms >= it.hold && ms < it.end) w = 1 - ease.inout((ms - it.hold) / (it.end - it.hold));
        return {code: it.code, w};
      }) : [];
    }
    // flash the striking limb
    const flashC = new T.Color(C.flash), tmpC = new T.Color();
    function flash(active){
      const amt = {}; active.forEach(a => LIMB(a.code).forEach(n => amt[n] = Math.max(amt[n] || 0, a.w)));
      Object.keys(parts).forEach(n => { const p = parts[n], k = amt[n] || 0; tmpC.copy(p.base).lerp(flashC, k * (style === 'solid' ? .55 : .95));
        p.mat.color.copy(tmpC); if(p.mat.emissive) p.mat.emissive.copy(flashC).multiplyScalar(k * (style === 'holo' ? .9 : .25)); });
    }

    // ── camera / view ──────────────────────────────────────────────────────
    let az = (opt.view && opt.view[0] != null ? opt.view[0] : 52) * Math.PI / 180, el = (opt.view && opt.view[1] != null ? opt.view[1] : 8) * Math.PI / 180, dist = opt.dist || 4.5;
    const target = new T.Vector3(0, opt.lookY || .92, .15);
    function placeCam(){
      const w = wrap.clientWidth || 300, h = wrap.clientHeight || 300, aspect = w / h;
      cam.aspect = aspect; const fit = aspect < .75 ? .75 / aspect : 1; const d = dist * Math.min(1.9, fit) * (opt.zoom || 1);
      cam.position.set(target.x + Math.sin(az) * Math.cos(el) * d, target.y + Math.sin(el) * d, target.z + Math.cos(az) * Math.cos(el) * d);
      cam.lookAt(target); cam.updateProjectionMatrix();
    }
    if(opt.interactive){
      let drag = null;
      wrap.addEventListener('pointerdown', ev => { drag = {x: ev.clientX, y: ev.clientY, az, el}; wrap.setPointerCapture(ev.pointerId); });
      wrap.addEventListener('pointermove', ev => { if(!drag) return; az = drag.az - (ev.clientX - drag.x) * .012; el = Math.max(-.1, Math.min(1.1, drag.el + (ev.clientY - drag.y) * .008)); });
      const endDrag = () => drag = null; wrap.addEventListener('pointerup', endDrag); wrap.addEventListener('pointercancel', endDrag);
    }

    // ── loop ───────────────────────────────────────────────────────────────
    let last = performance.now(), raf = 0, size = [0, 0], tAll = 0, spin = 0;
    function frame(now){
      raf = requestAnimationFrame(frame);
      if(!wrap.isConnected || !wrap.offsetParent) return;
      const dt = Math.min(50, now - last); last = now; tAll += dt / 1000;
      const w = wrap.clientWidth, h = wrap.clientHeight;
      if(w !== size[0] || h !== size[1]){ size = [w, h]; renderer.setSize(w, h, false); }
      if(api.autoRotate) az += dt * .00025;
      let active = [];
      if(seq){
        clock += dt * speed;
        if(clock >= seq.len){
          if(seq.o.loop){ clock -= seq.len; fired = -1; seq.o.onCycle && seq.o.onCycle(); }
          else { clock = seq.len; }
        }
        active = weights(clock);
        seq.items.forEach((it, i) => { if(i > fired && clock >= it.impact){ fired = i; seq.o.onStrike && seq.o.onStrike(i, it.code); } });
      }
      const pose = blend(active, tAll);
      apply(pose); flash(active);
      if(opt.trails) updateTrails(active);
      placeCam(); renderer.render(scene, cam);
    }
    const tc = new T.Color(opt.trailColor || C.flash || '#fff'), bg = new T.Color(opt.trailFade || '#000');
    function updateTrails(active){
      const strength = {}; active.forEach(a => { const L = MT.STRIKES[a.code].side === 'rear' ? 'r' : 'l', limb = MT.STRIKES[a.code].limb;
        const k = (limb === 'hand' || limb === 'elbow') ? L + 'Glove' : L + 'Foot'; strength[k] = Math.max(strength[k] || 0, a.w); });
      Object.keys(trails).forEach(k => {
        const tr = trails[k], obj = k.endsWith('Glove') ? parts[k].mesh : parts[k].mesh;
        obj.getWorldPosition(tmpV); tr.on = Math.max(tr.on * .9, strength[k] || 0);
        tr.pts.unshift(tmpV.clone()); if(tr.pts.length > TRAIL_N) tr.pts.pop();
        for(let i = 0; i < TRAIL_N; i++){ const p = tr.pts[Math.min(i, tr.pts.length - 1)]; tr.pos[i * 3] = p.x; tr.pos[i * 3 + 1] = p.y; tr.pos[i * 3 + 2] = p.z;
          const f = tr.on * (1 - i / TRAIL_N); tmpC.copy(bg).lerp(tc, f); tr.col[i * 3] = tmpC.r; tr.col[i * 3 + 1] = tmpC.g; tr.col[i * 3 + 2] = tmpC.b; }
        tr.geo.attributes.position.needsUpdate = true; tr.geo.attributes.color.needsUpdate = true;
      });
    }
    raf = requestAnimationFrame(frame);

    const api = {
      el: wrap, renderer, autoRotate: !!opt.autoRotate,
      mount(host){ if(host && wrap.parentNode !== host) host.appendChild(wrap); return api; },
      play(codes, timing, o){ o = o || {}; seq = build(codes, timing, Object.assign({loop: true}, o)); clock = o.from || 0; fired = -1; if(o.speed) speed = o.speed; return api; },
      idle(){ seq = null; return api; },
      setSpeed(x){ speed = x; return api; },
      zoom(z, lookY){ opt.zoom = z; if(lookY != null) target.y = lookY; return api; },
      setView(a, e2){ if(a != null) az = a * Math.PI / 180; if(e2 != null) el = e2 * Math.PI / 180; return api; },
      get progress(){ return seq ? clock / seq.len : 0; },
      get speed(){ return speed; },
      get seq(){ return seq; },
      seek(ms){ clock = ms; fired = seq ? seq.items.filter(it => it.impact <= ms).length - 1 : -1; },
      dispose(){ cancelAnimationFrame(raf); renderer.dispose(); wrap.remove(); }
    };
    return api;
  }

  // ── Stretch mode (PLAN-stretch-module § 15.1, S12) ───────────────────────
  // Additive: combos keep create(); stretches use createStretch(host) — same solid
  // materials + stage lights, kit "stretch" (hands, no gloves), driven by StretchPose FK:
  // full-body grounding, root pitch/roll, 2-segment spine, neck tilt, target tint,
  // breathing holds, eased pose transitions, per-pose camera, 30 fps when static.
  const D = Math.PI / 180; let SP = null;
  const C = { body: STYLE_DEFAULTS.solid.body, skin: STYLE_DEFAULTS.solid.skin, shorts: '#23262d', hl: '#cdd6e0' };
  function webgl() { try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')); } catch (e) { return false; } }

  function createStretch(host) {
    SP = window.StretchPose; if (!SP) return null;
    const T = window.THREE;  // same renderer/lighting recipe as create({style:'solid'})
    if (!T || !webgl()) return null;
    const renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.outputEncoding = T.sRGBEncoding;
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFSoftShadowMap;
    renderer.domElement.style.cssText = 'display:block;width:100%;height:100%';
    host.appendChild(renderer.domElement);
    const scene = new T.Scene(), cam = new T.PerspectiveCamera(28, 1, .1, 50);
    // stage lighting (matches MT 'solid'), rims desaturated toward the chalk palette
    scene.add(new T.HemisphereLight('#9aa4c0', '#101014', .55));
    const key = new T.SpotLight('#fff4e0', 2.2, 12, .6, .5, 1); key.position.set(.6, 5.5, 2.2); key.target.position.set(0, .4, 0);
    key.castShadow = true; key.shadow.mapSize.set(1024, 1024); key.shadow.bias = -.0004; scene.add(key, key.target);
    const rimA = new T.DirectionalLight('#8fa0b8', .9); rimA.position.set(-3, 1.6, -1.5); scene.add(rimA);
    const rimB = new T.DirectionalLight('#cdd6e0', .7); rimB.position.set(3, 1.4, -1.8); scene.add(rimB);
    const floor = new T.Mesh(new T.CircleGeometry(2.2, 48), new T.ShadowMaterial({ opacity: .45 }));
    floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);
    const ring = new T.Mesh(new T.RingGeometry(1.05, 1.06, 96), new T.MeshBasicMaterial({ color: '#2a313a', transparent: true, opacity: .7 }));
    ring.rotation.x = -Math.PI / 2; ring.position.y = .001; scene.add(ring);

    const mat = c => new T.MeshStandardMaterial({ color: c, roughness: .62, metalness: .08 });
    const mats = { body: mat(C.body), skin: mat(C.skin), shorts: mat(C.shorts) };
    const hlMat = new T.MeshStandardMaterial({ color: C.hl, roughness: .45, metalness: .05, emissive: C.hl, emissiveIntensity: .16 });
    const fig = new T.Group(); scene.add(fig);
    const unitCyl = new T.CylinderGeometry(1, 1, 1, 18, 1, true), unitSph = new T.SphereGeometry(1, 20, 14);
    const parts = {};
    SP.SEGMENTS.forEach(([a, b, r0, r1, reg]) => {
      const g = new T.Group();
      const m = reg === 'hips' || reg === 'core' ? mats.shorts : (/Hand|Fore|neck/.test(reg) ? mats.skin : mats.body);
      const cyl = new T.Mesh(new T.CylinderGeometry(r1, r0, 1, 18, 1, true), m);
      const c0 = new T.Mesh(unitSph, m), c1 = new T.Mesh(unitSph, m);
      c0.scale.setScalar(r0); c1.scale.setScalar(r1);
      [cyl, c0, c1].forEach(x => { x.castShadow = true; g.add(x); });
      fig.add(g);
      parts[reg + ':' + a] = { g, cyl, c0, c1, a, b, reg, base: m };
    });
    const head = new T.Mesh(unitSph, mats.skin); head.scale.set(SP.LEN.head * .82, SP.LEN.head * .95, SP.LEN.head * .88);
    head.castShadow = true; fig.add(head);

    const up = new T.Vector3(0, 1, 0), va = new T.Vector3(), vb = new T.Vector3(), q = new T.Quaternion();
    function place(J) {
      Object.values(parts).forEach(p => {
        va.fromArray(J[p.a]); vb.fromArray(J[p.b]);
        const L = va.distanceTo(vb) || 1e-4;
        p.cyl.scale.set(1, L, 1);
        p.cyl.position.copy(va).add(vb).multiplyScalar(.5);
        q.setFromUnitVectors(up, vb.clone().sub(va).normalize()); p.cyl.quaternion.copy(q);
        p.c0.position.copy(va); p.c1.position.copy(vb);
      });
      head.position.fromArray(J.head);
      const n = new T.Vector3().fromArray(J.head).sub(new T.Vector3().fromArray(J.neckTop)).normalize();
      head.quaternion.setFromUnitVectors(up, n);
    }
    function tint(pose) {
      const hl = SP.highlightRegions(pose);
      Object.values(parts).forEach(p => { const m = hl.has(p.reg) ? hlMat : p.base; p.cyl.material = p.c0.material = p.c1.material = m; });
      head.material = hl.has('neck') ? hlMat : mats.skin;
    }

    let cur = null, from = null, to = null, t0 = 0, dur = 1, breathing = false, raf = 0, last = 0, visible = true;
    const camT = { az: 35, el: 8, dist: 4.2 }, camC = { az: 35, el: 8, dist: 4.2 };
    function resize() {
      const w = host.clientWidth || 300, h = host.clientHeight || 300;
      renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix();
    }
    function frameCam(J) {
      let x0 = 1e9, x1 = -1e9, y1 = -1e9, z0 = 1e9, z1 = -1e9;
      Object.values(J).forEach(p => { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]); z0 = Math.min(z0, p[2]); z1 = Math.max(z1, p[2]); });
      const span = Math.max(x1 - x0, y1, z1 - z0, .9);
      camT.dist = 1.25 + span * 2.15; camT.cy = y1 * .45; camT.cx = (x0 + x1) / 2; camT.cz = (z0 + z1) / 2;
    }
    function applyCam() {
      ['az', 'el', 'dist', 'cy', 'cx', 'cz'].forEach(k => { if (camT[k] != null) camC[k] = camC[k] == null ? camT[k] : camC[k] + (camT[k] - camC[k]) * .08; });
      const az = camC.az * D, el = camC.el * D, d = camC.dist;
      cam.position.set((camC.cx || 0) + d * Math.cos(el) * Math.sin(az), (camC.cy || .5) + d * Math.sin(el) + .15, (camC.cz || 0) + d * Math.cos(el) * Math.cos(az));
      cam.lookAt(camC.cx || 0, camC.cy || .5, camC.cz || 0);
    }
    const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    function tick(now) {
      raf = requestAnimationFrame(tick);
      if (!visible || !to) return;
      const moving = now - t0 < dur;
      if (!moving && !breathing && now - last < 33) return;   // 30 fps when static
      last = now;
      let p = moving ? SP.lerp(from, to, ease(Math.min(1, (now - t0) / dur))) : to;
      if (breathing && !moving) p = SP.breathe(p, ((now / 1000) % 10) / 10);
      cur = p;
      const J = SP.fk(p);
      place(J); frameCam(J);
      camT.az = p.view[0]; camT.el = p.view[1];
      applyCam();
      renderer.render(scene, cam);
    }
    const onVis = () => { visible = document.visibilityState !== 'hidden'; };
    document.addEventListener('visibilitychange', onVis);
    const ro = window.ResizeObserver ? new ResizeObserver(resize) : null; if (ro) ro.observe(host); else window.addEventListener('resize', resize);
    resize();
    raf = requestAnimationFrame(tick);

    return {
      setPose(pose, ms) {
        const reduced = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
        from = cur || pose; to = pose; t0 = performance.now(); dur = reduced ? 1 : (ms == null ? 900 : ms);
        tint(pose);
      },
      breathe(on) { breathing = !!on && !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); },
      dispose() { cancelAnimationFrame(raf); document.removeEventListener('visibilitychange', onVis); if (ro) ro.disconnect(); renderer.dispose(); host.removeChild(renderer.domElement); },
    };
  }

  window.MTMannequin = {create, createStretch, GUARD, POSES: P};
})();
