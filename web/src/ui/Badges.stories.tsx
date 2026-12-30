import type { Meta, StoryObj } from "@storybook/react-vite";
import { Severity } from "./Severity";
import { Status } from "./Status";

const meta = { title: "Badges" } satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

export const Severities: Story = {
  render: () => (
    <div style={{ display: "flex", gap: 20 }}>
      {[4, 3, 2, 1].map((level) => (
        <Severity key={level} level={level} />
      ))}
    </div>
  ),
};
export const Statuses: Story = {
  render: () => (
    <div style={{ display: "flex", gap: 20 }}>
      <Status status="new" />
      <Status status="working" owner="Ben" />
      <Status status="closed" verdict="harmless" />
    </div>
  ),
};
