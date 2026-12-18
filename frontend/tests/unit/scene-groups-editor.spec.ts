import { expect, test } from "vitest";
import { fitSceneGroups, renderSceneGroupLayout } from "../../src/scene-groups-editor";
import type { SceneGroupsCatalogue } from "../../src/types";

const spec: SceneGroupsCatalogue = {
  groups: [{ lights: 10, reversed: false }, { lights: 10, reversed: true }, { lights: 10, reversed: false }],
  scenes: [{ scene_id: 1, effect_id: 2, name: "Sunrise" }],
  layout: { max_groups: 5, min_group_lights: 5 },
};
const scene = { scene_id: 1, effect_id: 2 };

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
