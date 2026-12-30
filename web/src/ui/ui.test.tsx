import { composeStories, type Meta } from "@storybook/react-vite";
import { cleanup, render } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, expect, test } from "vitest";

afterEach(cleanup);

// Every story is also a test: it must draw, and it must pass the accessibility rules that work without real layout.
const files = import.meta.glob<{ default: Meta }>("./*.stories.tsx", { eager: true });

for (const [file, stories] of Object.entries(files)) {
  for (const [name, Story] of Object.entries(composeStories(stories) as Record<string, React.FC>)) {
    test(`${file} ${name}`, async () => {
      const { container } = render(<Story />);
      const { violations } = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
      expect(violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
    });
  }
}
