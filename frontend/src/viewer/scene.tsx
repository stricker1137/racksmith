"use client";

import { Component, useLayoutEffect, useMemo, useRef, type ReactNode } from "react";
import { Canvas, useThree, type ThreeEvent } from "@react-three/fiber";
import { OrbitControls, OrthographicCamera, PerspectiveCamera } from "@react-three/drei";
import { BoxGeometry, Color, InstancedMesh, MathUtils, Object3D, Vector3 } from "three";
import type { OrbitControls as Controls } from "three-stdlib";
import type { Manifest, Material, Part, Vec3 } from "../api/model";

export type View = "iso" | "front" | "side" | "top";
export type Visibility = { framing: boolean; plywood: boolean; totes: boolean };

type Props = {
  manifest: Manifest;
  view: View;
  fitKey: number;
  orthographic: boolean;
  visible: Visibility;
  selected: string | null;
  onSelect: (id: string | null) => void;
};

const color: Record<Material, string> = { lumber: "#cf9e62", plywood: "#e5bd84", tote: "#23282d", lid: "#eab336" };
const directions: Record<View, Vec3> = { iso: [1.08, 0.72, 1.52], front: [0, 0, 1], side: [1, 0, 0], top: [0, 1, 0.0001] };

function LumberInstances({ parts, material, selected, onSelect }: {
  parts: Part[]; material: Material; selected: string | null; onSelect: Props["onSelect"];
}) {
  const instances = useRef<InstancedMesh>(null);
  const invalidate = useThree((state) => state.invalidate);
  useLayoutEffect(() => {
    if (!instances.current) return;
    const mesh = instances.current;
    const transform = new Object3D();
    const tint = new Color();
    parts.forEach((part, index) => {
      transform.position.set(part.position[0] / 1000, part.position[1] / 1000, -part.position[2] / 1000);
      transform.rotation.set(-part.rotation[0], -part.rotation[1], part.rotation[2], "XYZ");
      transform.scale.set(...part.dimensions.map((value) => value / 1000) as Vec3);
      transform.updateMatrix();
      mesh.setMatrixAt(index, transform.matrix);
      const variation = [...part.id].reduce((hash, letter) => hash * 31 + letter.charCodeAt(0) | 0, 0);
      tint.set(part.id === selected ? "#f08d4d" : color[material]);
      if (part.id !== selected && (material === "lumber" || material === "plywood")) {
        tint.multiplyScalar(0.86 + ((variation >>> 0) % 17) / 100);
      }
      mesh.setColorAt(index, tint);
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    mesh.computeBoundingSphere();
    invalidate();
  }, [parts, material, selected, invalidate]);

  const geometry = useMemo(() => new BoxGeometry(), []);
  useLayoutEffect(() => () => geometry.dispose(), [geometry]);
  function select(event: ThreeEvent<MouseEvent>) {
    if (event.delta > 4 || event.instanceId === undefined) return;
    event.stopPropagation();
    onSelect(parts[event.instanceId]?.id ?? null);
  }
  return <instancedMesh ref={instances} args={[geometry, undefined, parts.length]} onClick={select}>
    <meshStandardMaterial roughness={material === "lid" ? 0.43 : 0.83} metalness={0} />
  </instancedMesh>;
}

function Rig({ manifest, view, fitKey, orthographic }: Pick<Props, "manifest" | "view" | "fitKey" | "orthographic">) {
  const controls = useRef<Controls>(null);
  const camera = useThree((state) => state.camera);
  const invalidate = useThree((state) => state.invalidate);
  const { width, height } = useThree((state) => state.size);
  const [w, h, d] = manifest.dimensions;
  useLayoutEffect(() => {
    if (!controls.current || !width || !height || (orthographic !== ("isOrthographicCamera" in camera))) return;
    const center = new Vector3(w / 2000, h / 2000, -d / 2000);
    const radius = Math.hypot(w, h, d) / 2000;
    const aspect = width / height;
    const limitingHalfAngle = Math.atan(Math.tan(MathUtils.degToRad(19)) * Math.min(1, aspect));
    const direction = new Vector3(...directions[view]).normalize();
    camera.position.copy(center).addScaledVector(direction, radius / Math.sin(limitingHalfAngle) * 1.04);
    if ("isOrthographicCamera" in camera) camera.zoom = Math.min(width, height) / (radius * 2.13);
    camera.updateProjectionMatrix();
    controls.current.target.copy(center);
    controls.current.update();
    invalidate();
  }, [camera, d, h, w, width, height, view, fitKey, orthographic, invalidate]);
  return <>
    {orthographic ? <OrthographicCamera makeDefault near={0.01} far={120} /> : <PerspectiveCamera makeDefault fov={38} near={0.01} far={120} />}
    <OrbitControls ref={controls} enableDamping dampingFactor={0.16} minDistance={0.1} maxDistance={50}
      minZoom={8} maxZoom={2400} screenSpacePanning />
  </>;
}

class ViewportError extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? <div className="viewer-empty">WebGL is unavailable on this device. You can still use the measurements and plans.</div> : this.props.children; }
}

export default function Scene(props: Props) {
  const { manifest, selected, visible, onSelect } = props;
  const byMaterial = useMemo(() => {
    const entries: Record<Material, Part[]> = { lumber: [], plywood: [], tote: [], lid: [] };
    manifest.parts.forEach((part) => entries[part.material].push(part));
    return entries;
  }, [manifest.parts]);
  const span = Math.max(...manifest.dimensions) / 1000;
  return <ViewportError>
    <Canvas dpr={[1, 1.75]} gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }} frameloop="demand"
      onPointerMissed={() => onSelect(null)}
      fallback={<div className="viewer-empty">This browser cannot start WebGL. Measurements and plans are still available.</div>}
      aria-label="Interactive 3D rack model">
      <Rig {...props} />
      <hemisphereLight args={["#fff4e5", "#827970", 1.85]} />
      <directionalLight position={[-3, 5, 5]} intensity={2.65} color="#fff0d8" />
      <directionalLight position={[3, 2, -4]} intensity={1.25} color="#d4e1ff" />
      <gridHelper args={[Math.max(10, span * 5), 55, "#434850", "#2d3037"]}
        position={[manifest.dimensions[0] / 2000, -0.009, -manifest.dimensions[2] / 2000]} />
      {(Object.keys(byMaterial) as Material[]).filter((material) => byMaterial[material].length &&
        (material === "lumber" ? visible.framing : material === "plywood" ? visible.plywood : visible.totes))
        .map((material) => <LumberInstances key={`${material}-${byMaterial[material].length}`}
          parts={byMaterial[material]} material={material} selected={selected} onSelect={onSelect} />)}
    </Canvas>
  </ViewportError>;
}
