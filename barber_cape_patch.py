"""Visual-only additive patch for the BarberDZ 3D chair cape."""
from pathlib import Path


def patch_barber_cape_visual_only():
    """Add a draped, motion-responsive barber cape without changing chair actions."""
    studio3d_path = Path("/tmp/lumiere-barber-runtime/static/js/studio3d.js")
    if not studio3d_path.is_file():
        raise RuntimeError("Could not locate the 3D chair model for the barber cape.")
    studio = studio3d_path.read_text(encoding="utf-8")

    chair_hook = "    // Single large invisible hit volume preserves original click/hover booking behaviour."
    if "    this.buildBarberCape();" not in studio:
        if studio.count(chair_hook) != 1:
            raise RuntimeError("Could not safely locate the chair visual insertion point for the cape.")
        studio = studio.replace(chair_hook, "    this.buildBarberCape();\n\n" + chair_hook, 1)

    method_hook = "  buildFloatingDust() {"
    cape_methods = r"""  buildBarberCape() {
    if (!this.chairSeatPivot || this.barberCapeMesh) return;

    // Fine woven texture, kept nearly black so the chair remains the visual focus.
    const clothCanvas = document.createElement('canvas');
    clothCanvas.width = 128;
    clothCanvas.height = 128;
    const clothContext = clothCanvas.getContext('2d');
    clothContext.fillStyle = '#08090c';
    clothContext.fillRect(0, 0, 128, 128);
    clothContext.lineWidth = 1;
    for (let y = 0; y < 128; y += 3) {
      clothContext.strokeStyle = (y % 6 === 0) ? 'rgba(75,80,88,0.18)' : 'rgba(0,0,0,0.20)';
      clothContext.beginPath(); clothContext.moveTo(0, y + 0.5); clothContext.lineTo(128, y + 0.5); clothContext.stroke();
    }
    for (let x = 0; x < 128; x += 3) {
      clothContext.strokeStyle = (x % 6 === 0) ? 'rgba(65,70,78,0.15)' : 'rgba(0,0,0,0.18)';
      clothContext.beginPath(); clothContext.moveTo(x + 0.5, 0); clothContext.lineTo(x + 0.5, 128); clothContext.stroke();
    }
    const clothTexture = new THREE.CanvasTexture(clothCanvas);
    clothTexture.wrapS = THREE.RepeatWrapping;
    clothTexture.wrapT = THREE.RepeatWrapping;
    clothTexture.repeat.set(2.5, 7);
    if (THREE.SRGBColorSpace) clothTexture.colorSpace = THREE.SRGBColorSpace;
    if (this.renderer && this.renderer.capabilities) {
      clothTexture.anisotropy = Math.min(4, this.renderer.capabilities.getMaxAnisotropy());
    }

    const capeMaterial = new THREE.MeshPhysicalMaterial({
      color: 0x24272c, map: clothTexture, bumpMap: clothTexture, bumpScale: 0.005,
      roughness: 0.94, metalness: 0.0, clearcoat: 0.035, clearcoatRoughness: 0.92,
      sheen: 0.32, sheenColor: new THREE.Color(0x343941), sheenRoughness: 0.98,
      side: THREE.DoubleSide,
    });

    // Drape from behind the headrest, over its crown, down the backrest,
    // across the seat and loosely over the front edge of the chair.
    const drapeCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0, 1.305, -0.435),
      new THREE.Vector3(0, 1.285, -0.305),
      new THREE.Vector3(0, 1.225, -0.185),
      new THREE.Vector3(0, 1.105, -0.105),
      new THREE.Vector3(0, 0.855, -0.102),
      new THREE.Vector3(0, 0.615, -0.092),
      new THREE.Vector3(0, 0.405, -0.068),
      new THREE.Vector3(0, 0.292, -0.018),
      new THREE.Vector3(0, 0.252, 0.105),
      new THREE.Vector3(0, 0.238, 0.260),
      new THREE.Vector3(0, 0.205, 0.402),
      new THREE.Vector3(0, 0.095, 0.505),
      new THREE.Vector3(0, -0.105, 0.565),
    ], false, 'catmullrom', 0.28);

    const rows = 58, columns = 34;
    const vertexCount = rows * columns;
    const vertices = new Float32Array(vertexCount * 3);
    const uvs = new Float32Array(vertexCount * 2);
    const basePositions = new Float32Array(vertexCount * 3);
    const vertexMotion = new Float32Array(vertexCount * 3);
    const indices = [];

    for (let row = 0; row < rows; row++) {
      const v = row / (rows - 1);
      const center = drapeCurve.getPointAt(v);
      const tangent = drapeCurve.getTangentAt(v).normalize();
      const normalY = -tangent.z;
      const normalZ = tangent.y;
      const halfWidth = 0.565 + 0.055 * Math.sin(Math.PI * v) + 0.105 * v;

      for (let column = 0; column < columns; column++) {
        const u = (column / (columns - 1)) * 2 - 1;
        const edge = Math.abs(u);
        const index = row * columns + column;
        const offset = index * 3;
        const uvOffset = index * 2;
        const folds = (
          Math.sin(u * 23 + v * 8.5) * 0.0065 +
          Math.sin(u * 43 - v * 15) * 0.0028
        ) * (0.58 + 0.42 * v);
        const edgeSag = 0.058 * Math.pow(edge, 2.15);
        const x = u * halfWidth + Math.sin(v * 8 + u * 4) * 0.006 * edge;
        const y = center.y - edgeSag + normalY * folds;
        const z = center.z + normalZ * folds + Math.sin(v * 18 + u * 4) * 0.0035;

        vertices[offset] = x; vertices[offset + 1] = y; vertices[offset + 2] = z;
        basePositions[offset] = x; basePositions[offset + 1] = y; basePositions[offset + 2] = z;
        vertexMotion[index * 3] = u;
        vertexMotion[index * 3 + 1] = v;
        vertexMotion[index * 3 + 2] = edge;
        uvs[uvOffset] = (u + 1) * 0.5;
        uvs[uvOffset + 1] = v * 6;

        if (row < rows - 1 && column < columns - 1) {
          const a = index, b = index + columns, c = index + columns + 1, d = index + 1;
          indices.push(a, b, d, b, c, d);
        }
      }
    }

    const capeGeometry = new THREE.BufferGeometry();
    capeGeometry.setAttribute('position', new THREE.BufferAttribute(vertices, 3));
    capeGeometry.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
    capeGeometry.setIndex(indices);
    capeGeometry.computeVertexNormals();
    capeGeometry.computeBoundingSphere();
    capeGeometry.userData.capeBasePositions = basePositions;
    capeGeometry.userData.capeVertexMotion = vertexMotion;

    this.barberCapeMesh = new THREE.Mesh(capeGeometry, capeMaterial);
    this.barberCapeMesh.name = 'draped-black-barber-cape';
    this.barberCapeMesh.castShadow = true;
    this.barberCapeMesh.receiveShadow = true;
    this.barberCapeMesh.renderOrder = 3;
    // Parent it to the same reclining seat pivot so all chair transforms carry the fabric.
    this.chairSeatPivot.add(this.barberCapeMesh);
    this.barberCapeLastYaw = this.chairGroup ? this.chairGroup.rotation.y : 0;
    this.barberCapeWasFluttering = false;
  }

  updateBarberCape(time, dt) {
    const mesh = this.barberCapeMesh;
    if (!mesh || !this.chairGroup || !mesh.geometry) return;
    const geometry = mesh.geometry;
    const position = geometry.getAttribute('position');
    const base = geometry.userData.capeBasePositions;
    const motion = geometry.userData.capeVertexMotion;
    if (!position || !base || !motion) return;

    const yaw = this.chairGroup.rotation.y;
    const deltaTime = Math.max(0.001, Math.min(Number(dt) || 0.016, 0.05));
    const angularSpeed = Math.abs(yaw - (this.barberCapeLastYaw ?? yaw)) / deltaTime;
    this.barberCapeLastYaw = yaw;

    // Only flutter during the existing 360-degree spin; no timeline or booking logic changes.
    const spinning = Boolean(this.chairSequence && this.chairSequence.phase === 'spin');
    const strength = spinning ? Math.min(0.028, angularSpeed * 0.0048) : 0;

    if (strength < 0.00035) {
      if (this.barberCapeWasFluttering) {
        for (let i = 0; i < position.count; i++) {
          const offset = i * 3;
          position.array[offset] = base[offset];
          position.array[offset + 1] = base[offset + 1];
          position.array[offset + 2] = base[offset + 2];
        }
        position.needsUpdate = true;
        geometry.computeVertexNormals();
        this.barberCapeWasFluttering = false;
      }
      return;
    }

    this.barberCapeWasFluttering = true;
    for (let i = 0; i < position.count; i++) {
      const offset = i * 3;
      const u = motion[i * 3], v = motion[i * 3 + 1], edge = motion[i * 3 + 2];
      const freeDrape = Math.pow(Math.max(0, (v - 0.20) / 0.80), 1.55);
      const edgeResponse = 0.22 + 0.78 * Math.pow(edge, 1.8);
      const phase = time * 11.5 - v * 18 + u * 4.8;
      const ripple = Math.sin(phase) * 0.68 + Math.sin(phase * 1.73 + u * 2.5) * 0.32;
      const lift = strength * freeDrape * edgeResponse * ripple;
      position.array[offset] = base[offset] +
        Math.sign(u) * strength * freeDrape * edgeResponse *
        Math.sin(time * 8.5 + v * 13 + u * 3) * 0.20;
      position.array[offset + 1] = base[offset + 1] + lift * 0.30 +
        strength * freeDrape * edgeResponse * Math.sin(time * 7.3 + v * 10 - u * 3) * 0.14;
      position.array[offset + 2] = base[offset + 2] + lift * 0.95;
    }
    position.needsUpdate = true;
    geometry.computeVertexNormals();
  }

"""
    if "  buildBarberCape() {" not in studio:
        if studio.count(method_hook) != 1:
            raise RuntimeError("Could not safely locate the 3D class method insertion point for the cape.")
        studio = studio.replace(method_hook, cape_methods + method_hook, 1)

    animate_hook = "    // Gentle camera breathing & transition between hero and sheet-open state"
    if "    this.updateBarberCape(t, dt);" not in studio:
        if studio.count(animate_hook) != 1:
            raise RuntimeError("Could not safely locate the 3D frame update point for cape motion.")
        studio = studio.replace(
            animate_hook,
            "    this.updateBarberCape(t, dt);\n\n" + animate_hook,
            1,
        )

    studio3d_path.write_text(studio, encoding="utf-8")
