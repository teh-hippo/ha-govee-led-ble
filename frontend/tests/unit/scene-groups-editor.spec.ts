import { expect, test } from "vitest";
import { fitSceneGroups, renderSceneGroupLayout, resizeSceneGroup, sceneGroupLayoutError, splitSceneGroup } from "../../src/scene-groups-editor";
import type { SceneGroupsCatalogue } from "../../src/types";

const spec: SceneGroupsCatalogue = {
  groups: [{ lights: 10, reversed: false }, { lights: 10, reversed: true }, { lights: 10, reversed: false }],
  scenes: [{ scene_id: 1, effect_id: 2, name: "Sunrise" }],
  layout: { max_groups: 5, min_group_lights: 1, min_lights_to_split: 10 },
  directions: ["Forward", "Reversed"] as [string, string],
};
const scene = { scene_id: 1, effect_id: 2 };

test("a boundary can leave fewer than five lights, but splitting still needs ten", () => {
  const groups = spec.groups.slice(0, 2).map(group => ({ ...group, lights: 9 }));
  const layout = { ...spec, groups };
  expect(splitSceneGroup(groups, 0, layout)).toBeUndefined();
  expect(splitSceneGroup(spec.groups, 0, spec)?.map(group => group.lights)).toEqual([5, 5, 10, 10]);
  const resized = resizeSceneGroup(groups, 0, 14, layout);
  expect(resized).toEqual([{ lights: 14, reversed: false }, { lights: 4, reversed: true }]);
  expect(sceneGroupLayoutError(resized ?? [], layout)).toBeUndefined();
  expect(resizeSceneGroup(groups, 0, 18, layout)).toBeUndefined();
});

test("an effect follows a new group count, keeping the scenes of groups that remain", () => {
  expect(fitSceneGroups({ kind: "scene_groups", assignments: [scene] }, spec).assignments).toEqual([scene, null, null]);
  expect(fitSceneGroups({ kind: "scene_groups", assignments: [scene, scene, scene, scene] }, spec).assignments)
    .toEqual([scene, scene, scene]);
});

test("a layout save sends the layout the edit started from and is refused once the light reports another", () => {
  const base = spec.groups.slice(0, 2).map(group => ({ ...group, lights: 15 }));
  const saved: unknown[] = [];
  const template = renderSceneGroupLayout(spec, {
    base, draft: base.map(group => ({ ...group, reversed: !group.reversed })), disabled: false,
    change: () => undefined, save: (expected, groups) => saved.push({ expected, groups }),
  });
  expect(JSON.stringify(template.values)).toContain("layout changed while you were editing");
  expect(saved).toEqual([]);
});
